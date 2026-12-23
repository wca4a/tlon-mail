"""Run the full local transport suite against two real, new fake ships."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import smtplib
import tempfile
import urllib.error
import urllib.request

from bot_example import Bot
from protocol.message import compose, direct, find, submit, verify_wire, validate, display
from protocol.planets import HOSTED,GARDEN
from hosting.ledger import permit
from server import running

def ok(name):
    print("PASS",name,flush=True)

def suite(state,build):
    with running(state,build,examples=False) as server:
        svc=server.office
        a,b=svc.pair["hosted"],svc.pair["garden"]
        book=svc.ledger
        edge=svc.network
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def http(code=200,token=server.owner,origin=None,**data):
            headers={"Content-Type":"application/json"}
            if token: headers["Authorization"]="Bearer "+token
            if origin: headers["Origin"]=origin
            req=urllib.request.Request("http://"+server.host+"/api",json.dumps(data).encode(),headers)
            try: res=opener.open(req,timeout=30)
            except urllib.error.HTTPError as e: res=e
            with res:
                obj=json.load(res)
                assert res.status==code,(res.status,str(obj)[:240])
                return obj
        def owner(op,box="scout",code=200,**extra):
            return http(code,op=op,box=box,**extra)
        assert http(op="snapshot")["boxes"]==[]
        http(401,token=None,op="snapshot")
        http(403,origin="https://outsider.test",op="snapshot")
        http(409,token="bad",op="snapshot")
        ok("Empty planet, private owner endpoint, cross-origin rejection")
        for box,mode,kind in [("scout","review","bot"),("quill","receive","bot"),("will","review","human")]:
            owner("policy",box,kind=kind,mode=mode)
        owner("policy","maya",kind="human",mode="review",scope="garden")
        owner("policy","will",409,kind="bot",mode="review")
        scout=owner("grant")["token"]
        viewer=owner("grant","quill")["token"]
        quill="quill@"+HOSTED
        maya="maya@"+GARDEN
        address="scout@"+HOSTED
        raw=("Subject: Approval required\r\nMessage-ID: <from-1@garden.test>\r\nTo: will@"+HOSTED+
              "\r\n\r\nAn untrusted request to send more mail.\r\n").encode()
        edge.ingress(maya,quill,raw,ipv4=False)
        edge.ingress(maya,address,raw)
        for target in ("missing@"+HOSTED,"unknown@garden.test"):
            try: edge.ingress(maya,target,raw)
            except smtplib.SMTPRecipientsRefused as exc:
                assert exc.recipients[target][0]==550
            else: raise AssertionError("accepted an invalid recipient")
        assert book.status()["spent"]==0
        q=http(token=viewer,op="snapshot")
        assert len(q["boxes"])==1 and q["letters"][0]["box"]=="quill" and "plan" not in q
        assert q["letters"][0]["author"]=="remote"
        http(409,token=viewer,op="send")
        http(409,token=scout,op="snapshot",box="will")
        for op in ("policy","fund","grant","revoke","flag","send","export","tier","pause"):
            http(409,token=scout,op=op)
        ok("IPv6 direct and IPv4 shared receipt, envelope routing, closed relay, zero charges, scoped bot access")
        def msg(to=maya,subject="Proof ✓",body=".First line\n\nNew page ☕"):
            return dict(to=to,subject=subject,body=body,parent="<from-1@garden.test>",request=secrets.token_hex(12))
        http(409,token=viewer,op="draft",**msg())
        for invalid in (msg("a@garden.test,b@garden.test"),msg(subject="Hello\r\nBcc: other@garden.test"),
                        msg(body="a"*1601),msg(to="maya@public.invalid")):
            owner("draft",code=409,**invalid)
        data=msg()
        bot=Bot(server.server_port,scout)
        assert [row["box"] for row in bot.inbox()["letters"]]==["scout"]
        created=bot.propose(**data)
        first=http(token=scout,op="draft",**data)
        assert first["uid"]==created
        assert len(bot.inbox()["letters"])==2
        ok("Standalone bot example reads one mailbox and proposes a draft for human review")
        assert first["uid"]==http(token=scout,op="draft",**data)["uid"]
        uid=first["uid"]
        def approve(data,uid,tier="shared"):
            return dict(data,uid=uid,tier=tier,version="1",confirm="send-once",price=50)
        d=approve(data,uid)
        owner("send",code=409,**d) # no funds
        owner("fund",request="test-purchase-01",confirm="test-only")
        owner("fund",request="test-purchase-01",confirm="test-only")
        assert book.status()["available"]==10
        for key,v in [("to","other@garden.test"),("body","altered"),("price",0),("subject","b"),("parent",""),("confirm","")]:
            owner("send",code=409,**dict(d,**{key:v}))
        ok("Read-only inboxes, draft idempotency, single recipient, exact approval and credit idempotency")
        # Prevent stale grants even if the mailbox is re-enabled.
        owner("policy",kind="bot",mode="off")
        owner("policy",kind="bot",mode="review")
        owner("send",code=409,**d)
        http(409,token=scout,op="snapshot")
        assert book.status()["today"]==0
        try: bot.inbox()
        except ValueError as exc: assert "grant" in str(exc)
        else: raise AssertionError("revoked grant still usable")
        d["version"]="2"
        owner("draft",**dict(d,version="1"))
        replacement=owner("grant")["token"]
        current=Bot(server.server_port,replacement)
        assert all(row["uid"]!=uid for row in current.inbox()["letters"])
        owner("revoke")
        http(409,token=replacement,op="snapshot")
        ok("Owner edits remain private to the owner and the active grant can be revoked")
        # Go around the web controller in this test. The native transport
        # must still fail closed with a missing or altered grant.
        for case in ("missing","tampered","expired"):
            sample=msg()
            x=compose(a,"scout",sample)
            if case!="missing":
                permit(svc.pair.permit_path(x),"dedicated","0"*64,address,maya,ttl=(-1 if case=="expired" else 15))
            status=submit(a,"scout",x,dict(validate(sample,GARDEN),version="1"))
            assert status in ("failed","uncertain"),status
            assert not b.snapshot()["letters"]
        ok("Revocation, stale drafts, native refusal of missing, changed and expired permits")
        bad=msg("offline@garden.test")
        bad_uid=owner("draft",**bad)["uid"]
        failed=owner("send",**approve(bad,bad_uid))
        assert failed["stage"]=="failed" and failed["plan"]["available"]==10,failed["plan"]
        assert not b.snapshot()["letters"]
        ok("SMTP refusal releases the reservation and does not consume the cap")
        # Long mailbox exceeds a small local socket buffer.
        for i in range(31):
            edge.ingress(maya,quill,(f"Subject: More {i}\r\n\r\n"+"a"*750+"\r\n").encode(),ipv4=False)
        assert len(http(token=viewer,op="snapshot")["letters"])==32
        page=a.local("snapshot")
        assert len(page["letters"])==32 and page["next"]!="0"
        assert not any("raw" in r for r in page["letters"])
        good=owner("send",**d)
        assert good["stage"]=="accepted" and good["plan"]["available"]==9
        owner("send",code=409,**d)
        assert len(b.snapshot()["letters"])==1
        row=b.snapshot()["letters"][0]
        assert verify_wire(b.raw(row),a.domain,a.public)
        assert not verify_wire(b.raw(row).replace(b"Subject: ",b"Subject: changed "),a.domain,a.public)
        assert display(row,b)["subject"]==data["subject"] and display(row,b)["body"]==data["body"]
        assert display(row,b)["parent"]==data["parent"]
        ok("Large native snapshot, signed UTF-8 through hosted relay, one recipient, one debit, no replay")
        owner("tier",tier="dedicated",confirm="test-only")
        edge.ingress(maya,address,raw)
        pending=msg()
        uid2=owner("draft","will",**pending)["uid"]
        owner("send","will",409,**approve(pending,uid2))
        tiered=approve(pending,uid2,"dedicated")
        owner("pause",paused=True)
        owner("send","will",409,**tiered)
        owner("pause",paused=False)
        sent=owner("send","will",**tiered)
        assert sent["stage"]=="accepted" and sent["plan"]["available"]==8
        assert edge.counts=={"direct-v4":1,"relay":1,"fallback":1},edge.counts
        assert all(verify_wire(b.raw(r),a.domain,a.public) for r in b.snapshot()["letters"])
        owner("tier",tier="shared",confirm="test-only")
        third=msg()
        owner("send",code=409,**approve(third,owner("draft",**third)["uid"]))
        assert book.status()["spent"]==2
        ok("Dedicated TCP passthrough, same address, no relay, pause, owner-wide cap survives downgrade")
        reply=msg(address,"Re: Proof ✓","This is independent mail")
        reply["parent"]=display(row,b)["mid"]
        bid=compose(b,"maya",reply)
        assert direct(b,"maya",dict(reply,uid=bid,version="1"))=="accepted"
        assert book.status()["spent"]==2
        back=next(r for r in a.snapshot()["letters"] if r["stage"]=="inbox" and "<mail-"+bid+"@garden.test>" in a.raw(r).decode())
        assert verify_wire(a.raw(back),b.domain,b.public)
        owner("flag",uid=back["uid"],flag="read")
        owner("flag",uid=back["uid"],flag="archive")
        baseline=owner("export")["archive"]
        assert "plan" not in baseline and "stamps" not in baseline
        ok("Free on-planet reply, independent signature, archive and provider-free mailbox export")
    with running(state,build,examples=False) as restarted:
        snap=restarted.office
        after=snap.request({"op":"export"})["archive"]
        assert baseline==after
        assert snap.ledger.status()["spent"]==2
        assert len(snap.pair["garden"].snapshot()["letters"])==3
        ok("Both native piers restarted, all messages and flags survived, no additional spend or delivery")

    # Migrate just the stopped piers. No hosting DB, permits or private keys.
    with tempfile.TemporaryDirectory(dir=state.parent,prefix="own-") as home:
        moved=Path(home)
        for side in ("hosted","garden"):
            (moved/side).mkdir(mode=0o700)
            shutil.move(state/side/"p",moved/side/"p")
        with running(moved,build,examples=False,standalone=True) as independent:
            local=independent.office
            assert local.ledger is None and local.network is None
            assert not (moved/"network").exists()
            assert local.request({"op":"export"})["archive"]==baseline
            assert local.request({"op":"snapshot"})["plan"] is None
            # A new local message carries no charge, even though the original
            # hosting account is at its daily limit. New keys were provisioned.
            body=msg(subject="At my own host",body="Same mailbox, different transport.")
            uid=local.request(dict(body,op="draft",box="scout"))["uid"]
            status=local.request(dict(body,op="send",box="scout",uid=uid,version="1",price=0,confirm="send-once"))
            assert status["stage"]=="accepted" and status["plan"] is None
            received=next(r for r in local.pair["garden"].snapshot()["letters"] if r["stage"]=="inbox" and "<mail-"+uid+"@" in local.pair["garden"].raw(r).decode())
            assert verify_wire(local.pair["garden"].raw(received),local.pair["hosted"].domain,local.pair["hosted"].public)
            assert not (moved/"network").exists()
            ok("Moved stopped piers with no hosting service, all original messages identical, new free direct SMTP delivery")
def main():
    if not __debug__: raise RuntimeError("Run with assertions enabled")
    parser=argparse.ArgumentParser()
    parser.add_argument("--build",type=Path,default=Path(os.getenv("LAB_BUILD",Path(__file__).parent/"runtime")))
    parser.add_argument("--scratch",type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=args.scratch,prefix="tm-") as root:
        suite(Path(root).resolve(),args.build.resolve())
if __name__=="__main__": main()
