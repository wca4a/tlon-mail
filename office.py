"""A local mail controller. The user controls both test ships in this fixture.
Scoped bot grants are independently revocable, read/draft only, and never
return raw RFC messages, API tokens, the wallet or another box's history.
"""
import email.policy
from email.message import EmailMessage
import email.utils
import json
from pathlib import Path
import secrets
import threading
import time

from protocol.message import box_id, check, Reject, compose, display, direct, TOKEN, find, attachment
from protocol.planets import DOMAIN, HOSTED, GARDEN, SHIP, PEER


HERE=Path(__file__).resolve().parent
EXAMPLES=json.loads((HERE/"examples.json").read_text())

class Office:
    def __init__(self,pair):
        self.pair=pair
        self.lock=threading.RLock()
        self.tokens={}
        self.ledger,self.network=None,None
        if pair.standalone: return
        from hosting.ledger import Ledger
        from hosting.network import Network
        from hosting.send import Outbound
        self.ledger=Ledger(pair.root/"network"/"postage.sqlite3","demo-owner")
        self.network=Network(pair,self.ledger)
        self.outbound=Outbound(pair["hosted"],self.ledger)

    def start(self,examples):
        if self.ledger: self.ledger.recover(self.pair["hosted"].snapshot()["letters"])
        if examples: self.seed()

    def seed(self):
        # Seed an empty data directory once, using TLS SMTP rather than
        # writing fabricated mailbox rows. Subsequent launches keep changes.
        once=self.pair.root/"examples-v1"
        if once.exists(): return
        if any(self.pair[k].snapshot()["boxes"] for k in DOMAIN):
            return
        for scope in DOMAIN:
            for box,kind,mode in EXAMPLES[scope]:
                self.policy(scope,box,kind,mode)
        if self.ledger: self.ledger.grant("demo-initial-stamps")
        for index in reversed(range(len(EXAMPLES["mail"]))):
            box,sender,subject,body,age,unread=EXAMPLES["mail"][index]
            msg=EmailMessage(policy=email.policy.SMTP)
            msg["From"]=sender+"@"+GARDEN
            msg["To"]=box+"@"+HOSTED
            msg["Subject"]=subject
            msg["Date"]=email.utils.formatdate(time.time()-60*age,usegmt=True)
            msg["Message-ID"]=f"<example-{index}@{GARDEN}>"
            msg.set_content(body,cte="base64",charset="utf-8")
            if self.network:
                self.network.ingress(str(msg["From"]),str(msg["To"]),msg.as_bytes(),ipv4=bool(index%2))
            else:
                from protocol.delivery import client
                a=self.pair["hosted"]
                with client(a.ip,a.port,a.cert) as smtp:
                    smtp.sendmail(str(msg["From"]),[str(msg["To"])],msg.as_bytes())
        a=self.pair["hosted"]
        for r in a.snapshot()["letters"]:
            v=display(r,a)
            i=int(v["mid"].split("-")[1].split("@")[0])
            if not EXAMPLES["mail"][i][-1]: a.command(r["box"],"flag",uid=r["uid"],flag="read")
        compose(a,"scout",dict(to="maya@garden.test",body=EXAMPLES["reply"],request="example-draft",
            subject="Re: "+EXAMPLES["mail"][0][2],parent="<example-0@garden.test>"),"bot")
        once.write_text(str(int(time.time())))

    def policy(self,scope,box,kind,mode):
        check(kind in ("bot","human") and mode in ("off","receive","review"),"Invalid mailbox policy.")
        check(self.pair[scope].command(box_id(box),"policy",mode=mode,kind=kind) in ("updated","unchanged"),
              "That identity is already reserved.")
        self.tokens={k:v for k,v in self.tokens.items() if v[:2]!=(scope,box)}

    def snapshot(self,scope,bot=None):
        p=self.pair[scope]
        snap=p.snapshot()
        if self.ledger and scope=="hosted": self.outbound.reconcile(snap["letters"])
        if bot:
            alias=bot[1]
            snap["boxes"]=[r for r in snap["boxes"] if r["id"]==alias]
            check(bot[0]==scope and snap["boxes"] and snap["boxes"][0]["epoch"]==bot[2]
                  and snap["boxes"][0]["mode"]!="off","This grant has expired.")
            snap["letters"]=[r for r in snap["letters"] if r["box"]==alias and
                             (r["stage"]=="inbox" or r["author"]=="bot")]
        rows=[display(r,p) for r in snap["letters"] if r["stage"]!="discarded"]
        # Use the synthetic fixture's Date only for the timestamp of the seed.
        for r in rows:
            if r["stage"]=="inbox" and r["mid"].startswith("<example-"):
                try:
                    raw=p.raw(find(snap["letters"],r["box"],r["uid"])).decode("ascii")
                    line=next(x[6:] for x in raw.split("\r\n") if x.startswith("Date: "))
                    r["ts"]=int(email.utils.parsedate_to_datetime(line).timestamp())
                except (ValueError,StopIteration,TypeError,OverflowError): pass
        result=dict(scope=scope,domain=p.domain,ship="~"+p.name,boxes=snap["boxes"],letters=rows)
        if not bot:
            result["independent"]=self.pair.standalone
            result["plan"]=self.ledger.status() if scope=="hosted" and self.ledger else None
            result["peerDomain"]=DOMAIN[PEER[scope]]
        return result

    def request(self,data,token=None):
        with self.lock:
            check(isinstance(data,dict),"Invalid request.")
            bot=None
            if token is not None:
                bot=self.tokens.get(token)
                check(bot,"Unknown or expired bot grant.")
            scope=bot[0] if bot else data.get("scope","hosted")
            check(scope in DOMAIN,"Unknown planet.")
            p=self.pair[scope]
            op=data.get("op")
            box=data.get("box")
            if bot:
                check(op in ("snapshot","draft") and box in (None,bot[1]),"This grant can read one mailbox and propose drafts.")
                check(data.get("scope",scope)==scope,"Wrong planet.")
                box=bot[1]
                # A persisted policy generation invalidates an old grant.
                self.snapshot(scope,bot)
                if op=="draft": check(not data.get("uid"),"Draft edits require the owner.")
            result={}
            if op=="snapshot": pass
            elif op=="policy": self.policy(scope,box,data["kind"],data["mode"])
            elif op=="grant":
                entry=next((x for x in p.snapshot()["boxes"] if x["id"]==box),None)
                check(entry and entry["mode"]!="off" and entry["kind"]=="bot","Enable a bot mailbox first.")
                self.tokens={k:v for k,v in self.tokens.items() if v[:2]!=(scope,box)}
                token=secrets.token_urlsafe(32)
                self.tokens[token]=(scope,box,entry["epoch"])
                return dict(token=token)
            elif op=="revoke":
                self.tokens={k:v for k,v in self.tokens.items() if v[:2]!=(scope,box)}
            elif op=="attachment":
                row=find(p.snapshot()["letters"],box_id(box),data["uid"])
                return attachment(p,row,data["index"],data["sha256"])
            elif op=="export":
                from protocol.archive import export_mail
                return dict(archive=export_mail(p))
            elif op=="import":
                from protocol.archive import import_mail
                result["imported"]=import_mail(p,data["archive"])
            elif op=="flag":
                check(data.get("flag") in ("archive","restore","read","unread","discard"),"Unknown flag.")
                check(isinstance(data["uid"],str),"Invalid item.")
                prev=find(p.snapshot()["letters"],box_id(box),data["uid"])
                if data["flag"]=="discard": check(prev["stage"]=="review","Only drafts can be discarded.")
                check(p.command(box,"flag",uid=data["uid"],flag=data["flag"])=="updated","Could not change message.")
            elif op=="draft":
                if data.get("uid"):
                    check(isinstance(data["uid"],str) and isinstance(data.get("version"),str),"Invalid version.")
                result["uid"]=compose(p,box,data,"bot" if bot else "owner")
            elif op=="send":
                check(data.get("confirm")=="send-once","Explicit approval required.")
                check(isinstance(data["uid"],str) and isinstance(data["version"],str),"Missing draft.")
                if scope=="hosted" and self.ledger: stage=self.outbound.send(box,data)
                else:
                    check(data.get("price")==0,"Self-hosted sends have no stamp fee.")
                    stage=direct(p,box,data)
                result.update(stage=stage,uid=data["uid"])
            elif op in ("fund","tier","pause"):
                check(scope=="hosted" and self.ledger,"This is a free independent planet.")
                if op=="fund":
                    check(data.get("confirm")=="test-only" and TOKEN.fullmatch(data.get("request","")),"Confirm test stamps.")
                    self.ledger.grant(data["request"])
                elif op=="tier":
                    check(data.get("confirm")=="test-only","Confirm local route change.")
                    self.ledger.change(data.get("tier"))
                else:
                    self.ledger.pause(data["paused"])
                    if data["paused"]:
                        for row in p.snapshot()["letters"]:
                            if row["stage"]=="queued": self.pair.permit_path(row["uid"]).unlink(missing_ok=True)
            else: raise Reject("Unknown action.")
            return dict(self.snapshot(scope,bot),**result)

