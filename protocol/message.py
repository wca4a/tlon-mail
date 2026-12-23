"""Local mail dialect for the demo. No Tlon accounts or postage required."""
import base64
import datetime
from email.header import decode_header, make_header
import hashlib
import re
import json
import subprocess
import time

from .planets import OPENSSL, DOMAIN, PEER
from .files import (Reject, check, MAX_FILES, upload, bundled, unpack, manifest, store,
                    parse, body_text, multipart)

ALIAS = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{8,80}")
MID = re.compile(r"<[A-Za-z0-9.+=_-]{1,100}@[A-Za-z0-9.-]{1,100}>")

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
    check(isinstance(body,str) and (body.strip() or data.get("attachments")) and len(body.encode("utf8"))<=1600
          and all(c in "\n\t" or (ord(c)>=32 and ord(c)!=127) for c in body),
          "Add a file or enter a message of up to 1,600 bytes.")
    parent=data.get("parent","")
    check(isinstance(parent,str) and (not parent or MID.fullmatch(parent)),"Invalid parent message.")
    return dict(to=peer,subject=subj,body=body,parent=parent)

def read_wire(text):
    try:
        msg=parse(text.encode("ascii") if isinstance(text,str) else text)
        mid=str(msg.get("Message-ID",""))
        parent=str(msg.get("In-Reply-To",""))
        files=[meta for meta,_ in unpack(msg)]
        return dict(subject=str(msg.get("Subject","(No subject)"))[:480],body=body_text(msg),
                    mid=mid if MID.fullmatch(mid) else "",parent=parent if MID.fullmatch(parent) else "",
                    attachments=files)
    except Exception:
        return dict(subject="Message unavailable",body="[Cannot display message]",mid="",parent="",attachments=[])

def attachment(p,row,index,key):
    """The caller must be an owner. Never resolve a hash supplied on its own."""
    check(type(index) is int and 0<=index<64,"Invalid file number.")
    files=unpack(parse(p.raw(row))) if row["stage"]=="inbox" else bundled(p.blobs,row)
    check(index<len(files) and files[index][0]["sha256"]==key,"File changed. Refresh to review it.")
    meta,raw=files[index]
    return dict(meta,data=base64.b64encode(raw).decode("ascii"))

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
                  b"from:to:message-id:subject:mime-version:content-type:content-transfer-encoding")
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

def display(row,p=None):
    r=dict(row)
    raw=r.pop("raw",None)
    files=r.pop("files","[]")
    r.pop("bundle",None)
    r.pop("wire",None)
    if r["stage"]=="inbox":
        if p is None:
            r.update(read_wire(raw))
        else:
            key=(r["box"],r["uid"])
            if key not in p.projections:
                try:
                    parsed=read_wire(p.raw(row))
                except Reject:
                    parsed=dict(subject="Content unavailable",body="[Restore the complete pier.]",mid="",parent="",attachments=[])
                else:
                    if len(p.projections)>=512: p.projections.pop(next(iter(p.projections)))
                    p.projections[key]=parsed
            else: parsed=p.projections[key]
            r.update(parsed)
    else:
        r["subject"]=decode_subject(r["subject"])
        r["attachments"]=json.loads(files)
    if r["stage"]=="failed":
        code=r.get("smtpCode","")
        r["failureKind"]=("temporary" if re.fullmatch(r"4[0-9]{2}",code)
                          else "permanent" if re.fullmatch(r"5[0-9]{2}",code)
                          else "protocol" if code in ("malformed","no-starttls","unexpected")
                          else "local")
    r["rank"]=int(r["rank"].replace(".",""))
    parts=re.fullmatch(r"~(\d+)\.(\d+)\.(\d+)\.\.(\d+)\.(\d+)\.(\d+)(?:\.\..*)?",r.pop("created"))
    if not parts: raise Reject("Invalid planet clock")
    r["ts"]=int(datetime.datetime(*map(int,parts.groups()),tzinfo=datetime.timezone.utc).timestamp())
    return r

def find(rows,box,uid):
    row=next((r for r in rows if r["box"]==box and r["uid"]==uid),None)
    check(row,"This message is unavailable.")
    return row

class AlreadySubmitted(Reject):
    def __init__(self,row):
        self.receipt={k:row.get(k,"") for k in ("uid","stage","smtpPhase","smtpCode")}
        super().__init__("Already submitted. Current status is "+row["stage"]+".")


def compose(p,box,data,author="owner"):
    box_id(box)
    payload=validate(data,DOMAIN[PEER[p.role]])
    req=data.get("request")
    check(isinstance(req,str) and TOKEN.fullmatch(req),"Missing draft request ID.")
    items=data.get("attachments",[])
    check(isinstance(items,list) and len(items)<=MAX_FILES,"Attach up to 8 files.")
    if items:
        directory=p.snapshot()["boxes"]
        check(any(b["id"]==box and b["mode"]=="review" and
                  (author=="owner" or b["kind"]=="bot") for b in directory),
              "Enable owner approval before attaching files.")
    if data.get("retryOf"):
        check(author=="owner" and not data.get("uid") and
              find(p.snapshot()["letters"],box,data["retryOf"])["stage"]=="failed",
              "Only a definite failure can be retried.")
    files=[]
    prior=None
    for item in items:
        check(isinstance(item,dict),"Invalid attachment.")
        if "data" in item:
            files.append(upload(item))
        else:
            # An owner may retain an existing file while editing, or copy
            # one from a failed attempt. No arbitrary hash or bot reuse.
            check(author=="owner","Bots must supply their own file bytes.")
            if prior is None:
                source=data.get("uid") or data.get("retryOf")
                prior=find(p.snapshot()["letters"],box,source)
                check(prior["stage"]=="failed" or (prior["stage"]=="review" and source==data.get("uid")),
                      "Choose a draft or a failed message.")
                existing=bundled(p.blobs,prior)
            original=next((pair for pair in existing if pair[0]==item),None)
            check(original,"File changed. Review the draft again.")
            files.append(original)
    editing=bool(data.get("uid"))
    check(not editing or author=="owner","Bots may propose a new draft only.")
    created=[]
    payload.update(files=manifest([m for m,_ in files]),
                   bundle=store(p.blobs,multipart(payload["body"],files),created=created) if files else "")
    if editing:
        result=p.command(box,"edit",uid=data["uid"],version=data["version"],author=author,**payload)
        if result=="updated": return data["uid"]
    else:
        result=p.command(box,"compose",request=req,author=author,**payload)
        if result.startswith("out-"): return result
    # Office serializes mutations. Remove only a new, unreferenced upload
    # after a definite refusal. An interrupted command may have committed.
    if created and not any(payload["bundle"] in (r["bundle"],r["wire"])
                           for r in p.snapshot()["letters"]):
        created[0].unlink(missing_ok=True)
    raise Reject("Draft was not saved ("+result+").")

def approval(p,box,data):
    payload=validate(data,DOMAIN[PEER[p.role]])
    snap=p.snapshot()
    row=find(snap["letters"],box,data["uid"])
    perm=next((b for b in snap["boxes"] if b["id"]==box),None)
    check(perm and perm["mode"]=="review" and perm["epoch"]==row["epoch"],
          "Mailbox permissions changed. Save a new version to review.")
    items=data.get("attachments",[])
    check(isinstance(items,list) and len(items)<=MAX_FILES,"Invalid attachment list.")
    files=manifest([upload(item)[0] if isinstance(item,dict) and "data" in item else item for item in items])
    check(row["version"]==data["version"] and row["peer"]==payload["to"] and
          all(row[k]==payload[k] for k in ("subject","body","parent")) and files==row["files"],
          "The draft or files changed. Review it again.")
    if row["stage"] in ("queued","sending","accepted","failed","uncertain"):
        raise AlreadySubmitted(row)
    check(row["stage"]=="review","This is no longer a draft.")
    bundled(p.blobs,row)
    return dict(payload,version=row["version"],files=files,bundle=row["bundle"])


def submit(p,box,uid,payload):
    result=p.command(box,"send",uid=uid,**dict({"files":"[]","bundle":""},**payload))
    check(result=="submitted","Approval declined ("+result+"). Refresh before trying again.")
    deadline=time.monotonic()+4
    while True:
        row=find(p.snapshot()["letters"],box,uid)
        if row["stage"]!="sending" or time.monotonic()>=deadline: return row["stage"]
        time.sleep(.08)


def direct(p,box,data):
    check(p.role=="garden" or p.pair.standalone,"Wrong test route.")
    return submit(p,box_id(box),data["uid"],approval(p,box,data))
