"""A local adapter for two disposable, isolated fake Urbit planets.

The protocol has no billing dependency. The two test roles have fixed local DNS
equivalents and no operator-provided Internet routes. Mail data lives in each pier.
"""
import contextlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import struct
import subprocess
import threading
import time
from .nouns import atom, data, text, jam, cue, unroll, from_json

HERE = Path(__file__).resolve().parent
HOSTED = "sampel-palnet.bots.test"
GARDEN = "garden.test"
DOMAIN = {"hosted": HOSTED, "garden": GARDEN}
PEER = {"hosted":"garden", "garden":"hosted"}
SHIP = {"hosted":"sampel-palnet", "garden":"palnet-sampel"}
BIND = {"hosted":"::1", "garden":"::1"}
OPENSSL = os.getenv("MAIL_OPENSSL") or ("/opt/homebrew/bin/openssl" if Path("/opt/homebrew/bin/openssl").is_file() else "openssl")

def private_dir(folder):
    folder.mkdir(exist_ok=True,parents=True,mode=0o700)
    if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
        raise ValueError("Use a private state directory (0700).")

def cert(folder, name, host):
    private_dir(folder)
    crt = folder/(name+".crt")
    key = folder/(name+".key")
    valid = crt.exists() and key.exists() and not subprocess.run(
        [OPENSSL,"x509","-checkend","86400","-noout","-in",str(crt)],capture_output=True).returncode
    if not valid:
        subprocess.run([OPENSSL,"req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
            "-nodes","-keyout",str(key),"-out",str(crt),"-days","14","-subj","/CN="+name,
            "-addext","subjectAltName=DNS:"+name+",IP:"+host,"-addext","basicConstraints=critical,CA:FALSE",
            "-addext","extendedKeyUsage=serverAuth"],check=True,capture_output=True)
    return crt,key

def available(address, exclude):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    for _ in range(100):
        with socket.socket(family) as sock:
            sock.bind((address,0))
            port = sock.getsockname()[1]
            if port not in exclude: return port
    raise OSError("Could not allocate a test port.")

def exact(sock,size):
    data=bytearray()
    while len(data)<size:
        part=sock.recv(size-len(data))
        if not part: raise EOFError("Local command ended early.")
        data+=part
    return bytes(data)

def stage(build,root):
    # Preserve the source checkout. Only populate new private test piers.
    for d in ["arvo","base-dev"]:
        if not (root/d).exists():
            shutil.copytree(build/d,root/d,symlinks=True)
    desk=root/"arvo"
    for source,target in [(HERE/"arvo/sys/vane/smtp.hoon","sys/vane/smtp.hoon"),
                          (HERE/"mail/app/mail.hoon","app/mail.hoon"),
                          (HERE/"mail-local.hoon","ted/mail-local.hoon")]:
        shutil.copy2(source,desk/target)
    bill=desk/"desk.bill"
    text=bill.read_text()
    if "    %mail\n" not in text:
        if text.count("    %ping\n")!=1: raise ValueError("Unexpected base desk.")
        bill.write_text(text.replace("    %ping\n","    %ping\n    %mail\n"))
    return desk

class Planet:
    def __init__(self, pair, role):
        self.pair=pair
        self.role=role
        self.name=SHIP[role]
        self.domain=DOMAIN[role]
        self.ip=pair.bind[role]
        self.root=pair.root/role
        self.mx="mx."+self.domain
        private_dir(self.root)
        self.cert,self.key=cert(self.root,self.mx,self.ip)
        self.sign=self.root/"signing.key"
        if not self.sign.exists():
            subprocess.run([OPENSSL,"genpkey","-algorithm","RSA","-pkeyopt","rsa_keygen_bits:2048",
                            "-out",str(self.sign)],capture_output=True,check=True)
        # Extract once on startup. Receipt verification needs only this public key.
        self.public=self.root/"signing.pub"
        self.public.write_bytes(subprocess.run([OPENSSL,"pkey","-in",str(self.sign),"-pubout"],
                                             check=True,capture_output=True).stdout)
        self.lock=threading.RLock()
        self.proc=None
        self.socket=self.root/"p/.urb/conn.sock"
        self.port=pair.port[role]
        self.binary=pair.build/"urbit"
        self.log=self.root/"runtime.log"
        self.blobs=self.root/"p/.urb/mail"
        self.projections={}

    def start(self):
        if self.proc is not None: raise RuntimeError("Already started")
        if (self.root/"p").exists() and not (self.root/"p/.urb/mail-v2").is_file():
            raise ValueError("Older or incomplete pier. Keep it intact and import an export into a new lab.")
        if len(os.fsencode(self.socket))>102:
            raise ValueError("Use a shorter data path for the two local Unix sockets.")
        peer=self.pair[PEER[self.role]]
        bundle=self.root/"trusted.crt"
        pem=peer.cert.read_bytes()
        if self.role=="hosted" and not self.pair.standalone: pem+=self.pair.relay_cert.read_bytes()
        bundle.write_bytes(pem)
        env={k:v for k,v in os.environ.items() if k in ["PATH","HOME","TMPDIR","LANG","LC_ALL","USER"]}
        env.update(URBIT_NO_MDNS="1",URBIT_SMTP_LAB_ISOLATE="1",
                   URBIT_SMTP_LAB_PORT=str(self.port),URBIT_MAIL_SIDE=("owned" if self.role=="hosted" and self.pair.standalone else self.role),
                   URBIT_MAIL_PEER_CERT=str(bundle),URBIT_MAIL_PEER_PORT=str(peer.port),
                   URBIT_MAIL_PEER_IP=peer.ip,URBIT_MAIL_PEER_MX=peer.mx,
                   URBIT_SMTP_LAB_CERT=str(self.cert),URBIT_SMTP_LAB_KEY=str(self.key),
                   URBIT_MAIL_DKIM_PATH=str(self.sign))
        if self.role=="hosted" and not self.pair.standalone:
            env.update(URBIT_MAIL_RELAY_PORT=str(self.pair.port["relay"]),URBIT_MAIL_GRANT=str(self.pair.grant))
        env.update(URBIT_MAIL_LOCAL_IP=self.ip,URBIT_MAIL_BLOBS=str(self.blobs))
        # Supply system roots explicitly on builds without compiled-in paths.
        import ssl
        roots=ssl.get_default_verify_paths().cafile
        if roots: env["URBIT_MAIL_CA_FILE"]=roots
        args=[str(self.binary),"--no-dock","-t","--lite-boot","-L","-b","127.0.0.1","--http-port",
              str(self.pair.port[self.role+"Http"])]
        if not (self.root/"p").exists():
            args+=["-F",self.name,"-B",str(self.pair.build/"brass.pill"),"-A",str(self.pair.kernel),"-c","p"]
        else:
            args+=["p"]
        with self.log.open("wb") as fp:
            self.proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,cwd=self.root,env=env,start_new_session=True,stdout=fp,stderr=fp)

    def ready(self):
        deadline=time.monotonic()+220
        while time.monotonic()<deadline:
            log=self.log.read_text(errors="replace")
            if self.proc.poll() is not None or "smtp: listener unavailable" in log:
                raise RuntimeError("Boot stopped. Inspect "+str(self.log))
            if "smtp: lab listener" in log and self.socket.is_socket():
                # The listener alone is not proof that the Gall agent loaded.
                if self.snapshot().get("schema")!="2":
                    raise RuntimeError("The mail agent and runtime must both be v0.2.")
                private_dir(self.blobs)
                (self.root/"p/.urb/mail-v2").touch(mode=0o600)
                return
            time.sleep(.2)
        raise TimeoutError("No mail listener. Inspect "+str(self.log))

    def stop(self):
        if self.proc is None: return
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=65)
        code=self.proc.returncode
        self.proc=None
        if code or self.socket.exists():
            raise RuntimeError(f"Runtime stopped ({code}). Inspect {self.log}")

    def local(self,verb,obj=None):
        if verb not in ("snapshot","raw","page","poke"): raise ValueError("Unknown local command.")
        # Only these fixed paths are used. %peek is read-only. Returning
        # the JSON noun directly also avoids the Khan thread close race with
        # larger responses over a small macOS Unix socket send buffer.
        if verb in ("snapshot","raw","page"):
            path=["snapshot"]
            if verb=="raw": path=["raw",obj["box"],obj["uid"]]
            if verb=="page": path=["page",obj]
            raw=jam([9,"peek",1,"once","gx","mail","v1",*path,"json",0])
        else:
            payload=json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode("utf-8")
            raw=jam([9,"fyrd","base","mail-local","noun","noun","poke",payload])
        with self.lock,socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
            sock.settimeout(30)
            sock.connect(str(self.socket))
            sock.sendall(struct.pack("<BI",0,len(raw))+raw)
            tag,size=struct.unpack("<BI",exact(sock,5))
            if tag or size<1 or size>16*1024*1024: raise ValueError("Invalid local response.")
            response=cue(exact(sock,size))
        if verb in ("snapshot","raw","page"):
            rid,kind,ok,omen,_,mark,content=unroll(response,6)
            if (rid,kind,ok,omen,mark)!=(9,atom("peek"),0,atom("omen"),atom("json")):
                raise RuntimeError("No planet snapshot. Inspect "+str(self.log))
            return from_json(content)
        rid,kind,ok,mark,value=unroll(response,4)
        if (rid,kind,ok,mark)!=(9,atom("avow"),0,atom("noun")):
            raise RuntimeError("No response from %mail. Inspect "+str(self.log))
        return json.loads(data(int(text(value).replace(".",""),16)))

    def snapshot(self):
        snap=self.local("snapshot")
        cursor=snap.pop("next","0")
        while cursor!="0":
            page=self.local("page",cursor)
            if int(page["next"].replace(".",""))>=int(cursor.replace(".","")):
                raise RuntimeError("Invalid mail page cursor.")
            snap["letters"].extend(page["letters"])
            cursor=page["next"]
        return snap

    def raw(self,row):
        """Read one wire, never every stored message in a single scry."""
        from .files import load,store,check
        with self.lock:
            check(row["stage"]=="inbox","Only received messages have original wire data.")
            if row["wire"]:
                return load(self.blobs,row["wire"])
            raw=self.local("raw",row).encode("ascii")
            if not raw:
                # An earlier view might already have packed this snapshot.
                cur=next(x for x in self.snapshot()["letters"]
                         if x["uid"]==row["uid"] and x["box"]==row["box"])
                if cur["wire"]: return load(self.blobs,cur["wire"])
            key=store(self.blobs,raw)
            check(self.command(row["box"],"pack",uid=row["uid"],wire=key)=="packed",
                  "The original message is still on the planet. Refresh to try again.")
            row["wire"]=key
            return raw

    def command(self,box,op,**fields):
        nonce=secrets.token_hex(12)
        data=dict(fields,op=op,mailbox=box+"@"+self.domain,nonce=nonce)
        data.setdefault("uid","")
        res=self.local("poke",data)
        if res["nonce"]!=nonce: raise RuntimeError("Unexpected local response.")
        return res["result"]

class Pair:
    def __init__(self,root,build,standalone=False,ipv4_peer=False):
        self.standalone=standalone
        self.bind=dict(BIND,garden="127.0.0.1" if ipv4_peer else "::1")
        self.root=Path(root).resolve()
        self.build=Path(build).resolve()
        private_dir(self.root)
        if not (self.build/"urbit").is_file(): raise RuntimeError("Build Vere before starting.")
        self.port={}
        for name in ["hosted","garden","hostedHttp","gardenHttp","relay","fallback"]:
            self.port[name]=available(self.bind.get(name,"127.0.0.1"),self.port.values())
        self.kernel=stage(self.build,self.root)
        if not self.standalone:
            self.relay_cert,self.relay_key=cert(self.root/"network","out.bots.test","127.0.0.1")
            self.fallback_cert,self.fallback_key=cert(self.root/"network","fallback.bots.test","127.0.0.1")
        self.grant=self.root/"network"/"permit"
        self.data={role:Planet(self,role) for role in DOMAIN}

    def permit_path(self,uid):
        import re
        if not re.fullmatch(r"out-[0-9.]+-[a-f0-9]{24}",uid):
            raise ValueError("Invalid hosted message ID.")
        return self.grant.with_name("permit."+uid)

    def __getitem__(self,key):
        return self.data[key]

    @contextlib.contextmanager
    def running(self):
        if not self.standalone:
            for stale in self.grant.parent.glob("permit.out-*"): stale.unlink()
        with contextlib.ExitStack() as resources:
            for p in self.data.values():
                resources.callback(p.stop)
                p.start()
            for p in self.data.values():
                p.ready()
            yield self

