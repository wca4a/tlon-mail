"""Local mail dialect for the demo. No Tlon accounts or postage required."""
import base64
import datetime
import email.policy
from email.parser import BytesParser
from email.header import decode_header, make_header
import hashlib
import re
import secrets
import subprocess
import time

from .planets import OPENSSL, DOMAIN, PEER

ALIAS = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{8,80}")
MID = re.compile(r"<[A-Za-z0-9.+=_-]{1,100}@[A-Za-z0-9.-]{1,100}>")

class Reject(ValueError): pass

def check(ok,message):
    if not ok: raise Reject(message)

def box_id(value):
    check(isinstance(value,str) and ALIAS.fullmatch(value) and value not in ("postmaster","abuse"),
          "Use a short lower-case name with letters, digits or dashes.")
    return value

def address(value,domain):
    check(isinstance(value,str) and value.endswith("@"+domain),"Send to one address at "+domain+" in this local build.")
    box_id(value.split("@")[0])
    check(value.count("@")==1,"Use a single recipient.")
    return value

def encode_subject(value):
    check(isinstance(value,str) and value.strip() and value==value.strip() and
          len(value.encode("utf8"))<=220 and all(ch.isprintable() for ch in value),
          "Use one subject line of up to 220 bytes.")
    if value.isascii() and "=?" not in value: return value
    parts=[]
    buf=b""
    for ch in value:
        data=ch.encode("utf-8")
        if len(buf)+len(data)>42:
            parts.append("=?utf-8?B?"+base64.b64encode(buf).decode()+"?=")
            buf=b""
        buf+=data
    parts.append("=?utf-8?B?"+base64.b64encode(buf).decode()+"?=")
    return " ".join(parts)

def decode_subject(value):
    try: return str(make_header(decode_header(value)))
    except Exception: return value

def validate(data,peer_domain):
    peer=address(data.get("to"),peer_domain)
    subj=encode_subject(data.get("subject"))
    body=data.get("body")
    check(isinstance(body,str) and body.strip() and len(body.encode("utf8"))<=1600
          and all(c in "\n\t" or (ord(c)>=32 and ord(c)!=127) for c in body),
          "Use plain text of up to 1,600 bytes.")
    parent=data.get("parent","")
    check(isinstance(parent,str) and (not parent or MID.fullmatch(parent)),"Invalid parent message.")
    return dict(to=peer,subject=subj,body=body,parent=parent)

def read_wire(text):
    # Opaque original is retained inside Gall. Render plain text only, never HTML.
    try:
        msg=BytesParser(policy=email.policy.default).parsebytes(text.encode("ascii"))
        part=msg.get_body(preferencelist=("plain",))
        body=part.get_content() if part is not None else "[No plain text part]"
        if not isinstance(body,str): body="[Unsupported body]"
        mid=str(msg.get("Message-ID",""))
        parent=str(msg.get("In-Reply-To",""))
        return dict(subject=str(msg.get("Subject","(No subject)"))[:480],
                    body=body.replace("\r\n","\n").replace("\r","\n"),
                    mid=mid if MID.fullmatch(mid) else "",parent=parent if MID.fullmatch(parent) else "")
    except Exception:
        return dict(subject="Message unavailable",body="[Cannot display plain text]",mid="",parent="")

def verify_wire(raw,domain,public):
    # Independent verification of the precise local signer dialect only.
    # No general-purpose DKIM claim. OpenSSL receives only this test peer's key.
    try:
        head,body=raw.split(b"\r\n\r\n",1)
        signature,fields=head.split(b"\r\n",1)
        prefix,b64=signature.rsplit(b"; b=",1)
        body_hash=base64.b64encode(hashlib.sha256(body).digest())
        names=b":".join(line.split(b":",1)[0].lower() for line in fields.split(b"\r\n"))
        required=(b"date:"+ (b"in-reply-to:" if fields.split(b"\r\n")[1].startswith(b"In-Reply-To: ") else b"")+
                  b"from:to:message-id:subject:content-type:content-transfer-encoding")
        expected=b"DKIM-Signature: v=1; a=rsa-sha256; c=simple/simple; d="+domain.encode()+b"; s=lab; h="+names+b"; bh="+body_hash
        if prefix!=expected or names!=required or not body.endswith(b"\r\n"): return False
        sig=base64.b64decode(b64,validate=True)
        if len(sig)!=256: return False
        # OpenSSL dgst takes signature bytes as a file. Use private scratch.
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            from pathlib import Path
            signature=Path(folder)/"sig"
            signature.write_bytes(sig)
            return not subprocess.run([OPENSSL,"dgst","-sha256","-verify",str(public),"-signature",str(signature)],
                      input=fields+b"\r\n"+prefix+b"; b=",capture_output=True).returncode
    except (ValueError,IndexError,subprocess.SubprocessError):
        return False

def display(row):
    r=dict(row)
    raw=r.pop("raw")
    if r["stage"]=="inbox": r.update(read_wire(raw))
    else: r["subject"]=decode_subject(r["subject"])
    r["rank"]=int(r["rank"].replace(".",""))
    parts=re.fullmatch(r"~(\d+)\.(\d+)\.(\d+)\.\.(\d+)\.(\d+)\.(\d+)(?:\.\..*)?",r.pop("created"))
    if not parts: raise Reject("Invalid planet clock")
    r["ts"]=int(datetime.datetime(*map(int,parts.groups()),tzinfo=datetime.timezone.utc).timestamp())
    return r

def find(rows,box,uid):
    row=next((r for r in rows if r["box"]==box and r["uid"]==uid),None)
    check(row,"This message is unavailable.")
    return row

def compose(p,box,data,author="owner"):
    box_id(box)
    payload=validate(data,DOMAIN[PEER[p.role]])
    req=data.get("request")
    check(isinstance(req,str) and TOKEN.fullmatch(req),"Missing draft request ID.")
    if data.get("uid"):
        check(author=="owner","Bots may propose a new draft only.")
        result=p.command(box,"edit",uid=data["uid"],version=data["version"],author=author,**payload)
        check(result=="updated","Draft was not saved ("+result+").")
        return data["uid"]
    uid=p.command(box,"compose",request=req,author=author,**payload)
    check(uid.startswith("out-"),"Draft was not saved ("+uid+").")
    return uid

def submit(p,box,uid,payload):
    result=p.command(box,"send",uid=uid,**payload)
    if result!="submitted": return "rejected"
    for _ in range(40):
        row=find(p.snapshot()["letters"],box,uid)
        if row["stage"]!="sending": return row["stage"]
        time.sleep(.1)
    return "uncertain"

def direct(p,box,data):
    # Self-hosted send, with the same exact-content confirmation in Gall.
    check(p.role=="garden" or p.pair.standalone,"Wrong test route.")
    payload=validate(data,DOMAIN[PEER[p.role]])
    return submit(p,box_id(box),data["uid"],dict(payload,version=data["version"]))

