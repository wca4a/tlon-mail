"""Closed IPv4 fallback, dedicated TCP routing and metered submission fixture."""
import contextlib
import email.policy
from email.parser import BytesParser
import re
import select
import smtplib
import socket
import socketserver
import ssl
import threading

from protocol.delivery import client
from protocol.files import MAX_LINES, MAX_WIRE, sha
from protocol.message import address, read_wire, verify_wire
from protocol.planets import HOSTED, GARDEN
from .ledger import digest

class Listener(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True
    request_queue_size=8
    def __init__(self,edge,role):
        self.edge,self.role=edge,role
        self.slots=threading.BoundedSemaphore(8)
        self.tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.minimum_version=ssl.TLSVersion.TLSv1_2
        self.tls.load_cert_chain(getattr(edge.pair,role+"_cert"),getattr(edge.pair,role+"_key"))
        super().__init__(("127.0.0.1",edge.pair.port[role]),Session)
    def verify_request(self,request,client_address):
        return client_address[0]=="127.0.0.1" and self.slots.acquire(False)
    def process_request_thread(self,*args):
        try: super().process_request_thread(*args)
        finally: self.slots.release()

def pipe_ipv4(a,planet):
    # TCP forwarding only. It never sees SMTP or the TLS keys.
    with socket.create_connection((planet.ip,planet.port),timeout=8) as b:
        for _ in range(500):
            ready,_,_=select.select([a,b],[],[],180)
            if not ready: return
            for source in ready:
                data=source.recv(16384)
                if not data: return
                (a if source is b else b).sendall(data)

class Session(socketserver.BaseRequestHandler):
    def handle(self):
        self.edge=self.server.edge
        self.is_relay=self.server.role=="relay"
        self.sock=self.request
        self.sock.settimeout(12)
        try:
            if not self.is_relay and self.edge.ledger.tier()=="dedicated":
                self.edge.record("direct-v4")
                return pipe_ipv4(self.sock,self.edge.pair["hosted"])
            self.entry()
        except (OSError,smtplib.SMTPException,ValueError):
            pass # A lost final acknowledgment remains uncertain. Never resend.
        finally:
            if self.sock is not self.request: self.sock.close()

    def reply(self,line):
        self.sock.sendall((line+"\r\n").encode("ascii"))

    def line(self):
        data=self.reader.readline(1002)
        if not data.endswith(b"\r\n") or len(data)>1001 or b"\r" in data[:-2] or b"\x00" in data:
            raise ValueError("Bad SMTP framing.")
        return data[:-2].decode("ascii")

    def entry(self):
        host="out.bots.test" if self.is_relay else "fallback.bots.test"
        self.reply("220 "+host+" ESMTP")
        with self.sock.makefile("rb") as self.reader:
            if not self.line().upper().startswith("EHLO "): return self.reply("503 EHLO required")
            self.reply("250-"+host+"\r\n250 STARTTLS")
            if self.line().upper()!="STARTTLS": return self.reply("530 STARTTLS required")
        self.reply("220 Ready")
        self.sock=self.server.tls.wrap_socket(self.sock,server_side=True)
        with self.sock.makefile("rb") as self.reader:
            if not self.line().upper().startswith("EHLO "): return self.reply("503 EHLO required")
            self.reply("250 "+host)
            sender=re.fullmatch(r"MAIL FROM:<([^<> ]+)>",self.line(),re.I)
            if not sender: return self.reply("501 Invalid sender")
            sender=sender[1]
            try: address(sender,HOSTED if self.is_relay else GARDEN)
            except ValueError: return self.reply("550 Refused")
            self.reply("250 Sender")
            target=re.fullmatch(r"RCPT TO:<([^<> ]+)>",self.line(),re.I)
            if not target: return self.reply("501 One recipient")
            target=target[1]
            dest=self.edge.pair["garden" if self.is_relay else "hosted"]
            try: address(target,dest.domain)
            except ValueError: return self.reply("550 Recipient not served")
            with contextlib.ExitStack() as stack:
                remote=None
                if not self.is_relay:
                    # Forward envelope right away for the planet's real policy check.
                    remote=stack.enter_context(client(dest.ip,dest.port,dest.cert))
                    if remote.mail(sender)[0]!=250: return self.reply("451 Deferred")
                    code=remote.rcpt(target)[0]
                    if code!=250: return self.reply(f"{code} Recipient unavailable")
                self.reply("250 Recipient")
                if self.line().upper()!="DATA": return self.reply("503 One recipient only")
                self.reply("354 Send message")
                buf=bytearray()
                for _ in range(MAX_LINES+1):
                    line=self.line()
                    if line==".": break
                    if line.startswith("."): line=line[1:]
                    buf.extend(line.encode("ascii")+b"\r\n")
                    if len(buf)>MAX_WIRE: return self.reply("552 Too large")
                else: return self.reply("552 Too many lines")
                raw=bytes(buf)
                if self.is_relay:
                    if not self.edge.authorize(sender,target,raw): return self.reply("550 No active grant")
                    remote=stack.enter_context(client(dest.ip,dest.port,dest.cert))
                    if remote.mail(sender)[0]!=250: return self.reply("451 Deferred")
                    code=remote.rcpt(target)[0]
                    if code!=250: return self.reply(f"{code} Recipient unavailable")
                code,_=remote.data(raw)
                if code==250:
                    self.edge.record("relay" if self.is_relay else "fallback")
                    self.reply("250 Accepted by planet")
                else:
                    self.reply(f"{code} Not accepted")
            if self.line().upper()=="QUIT": self.reply("221 Closing")

class Network:
    def __init__(self,pair,ledger):
        self.pair,self.ledger=pair,ledger
        self.counts={"direct-v4":0,"relay":0,"fallback":0}
        self.lock=threading.Lock()
    def record(self,key):
        with self.lock: self.counts[key]+=1
    def authorize(self,sender,target,raw):
        if not verify_wire(raw,HOSTED,self.pair["hosted"].public): return False
        mail=BytesParser(policy=email.policy.default).parsebytes(raw)
        if str(mail["From"])!=sender or str(mail["To"])!=target: return False
        parts=read_wire(raw.decode("ascii"))
        found=re.fullmatch(r"<mail-(out-[0-9.]+-[a-f0-9]{24})@"+re.escape(HOSTED)+">",parts["mid"])
        if not found: return False
        subject=next(value for name,value in mail.raw_items() if name.lower()=="subject")
        bundle=sha(raw.split(b"\r\n\r\n",1)[1]) if mail.is_multipart() else ""
        proof=digest(sender,found[1],target,subject,parts["body"],parts["parent"],bundle)
        return self.ledger.forward(found[1],proof)
    @contextlib.contextmanager
    def running(self):
        with contextlib.ExitStack() as stack:
            for role in ("relay","fallback"):
                srv=stack.enter_context(Listener(self,role))
                t=threading.Thread(target=srv.serve_forever,args=(.1,),daemon=True)
                t.start()
                stack.callback(t.join,3)
                stack.callback(srv.shutdown)
            yield self
    def ingress(self,sender,target,raw,ipv4=True):
        a=self.pair["hosted"]
        if ipv4:
            crt=a.cert if self.ledger.tier()=="dedicated" else self.pair.fallback_cert
            connection=client("127.0.0.1",self.pair.port["fallback"],crt)
        else:
            connection=client(a.ip,a.port,a.cert)
        with connection as smtp:
            return smtp.sendmail(sender,[target],raw)

