"""Optional hosted postage. No mailbox content or recipient lists in this DB."""
import contextlib
import datetime as dt
import hashlib
import os
from pathlib import Path
from protocol.files import MULTI
import sqlite3
import time
import secrets

CENTS = 50
DAILY, MONTHLY = 2, 10
IPV4_CENTS = 500
ACTIVE = "('reserved','forwarding','held','spent')"

class PolicyError(ValueError): pass

class Ledger:
    def __init__(self,db,owner,clock=time.time):
        self.path=str(db)
        self.owner=owner
        self.now=clock
        with self.tx() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS plans(
                owner TEXT PRIMARY KEY, tier TEXT NOT NULL, paused INTEGER NOT NULL)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS credits(
                owner TEXT NOT NULL, request TEXT NOT NULL, stamps INTEGER NOT NULL,
                ts INTEGER NOT NULL, PRIMARY KEY(owner,request))""")
            cur.execute("""CREATE TABLE IF NOT EXISTS postage(
                owner TEXT NOT NULL, item TEXT NOT NULL, digest TEXT NOT NULL,
                state TEXT NOT NULL, ts INTEGER NOT NULL, route TEXT NOT NULL,
                PRIMARY KEY(owner,item))""")
            cur.execute("INSERT OR IGNORE INTO plans VALUES(?, 'shared', 0)",(owner,))
    @contextlib.contextmanager
    def tx(self):
        con=sqlite3.connect(self.path,timeout=8)
        con.row_factory=sqlite3.Row
        try:
            with con:
                con.execute("BEGIN IMMEDIATE")
                yield con
        finally:
            con.close()
    def _plan(self,cur):
        return cur.execute("SELECT * FROM plans WHERE owner=?",(self.owner,)).fetchone()
    def tier(self):
        with self.tx() as cur: return self._plan(cur)["tier"]
    def change(self,tier):
        if tier not in ("shared","dedicated"): raise PolicyError("Unknown route.")
        with self.tx() as cur:
            if cur.execute("SELECT 1 FROM postage WHERE owner=? AND state IN ('reserved','forwarding')",(self.owner,)).fetchone():
                raise PolicyError("Wait for the current delivery to finish.")
            cur.execute("UPDATE plans SET tier=? WHERE owner=?",(tier,self.owner))
    def pause(self,paused):
        if type(paused)!=bool: raise PolicyError("Invalid pause setting.")
        with self.tx() as cur:
            cur.execute("UPDATE plans SET paused=? WHERE owner=?",(int(paused),self.owner))
    def grant(self,request,stamps=10):
        # Called by local demo funding and tests only. No endpoint accepts
        # a client-supplied number of stamps, price, account or payment ID.
        if not isinstance(request,str) or not 8<=len(request)<=80 or type(stamps)!=int or stamps<=0:
            raise PolicyError("Invalid credit record.")
        with self.tx() as cur:
            cur.execute("INSERT OR IGNORE INTO credits VALUES(?,?,?,?)",(self.owner,request,stamps,int(self.now())))
    def _snapshot(self,cur):
        now=dt.datetime.fromtimestamp(self.now(),dt.timezone.utc)
        day=now.replace(hour=0,minute=0,second=0,microsecond=0)
        month=day.replace(day=1)
        total=cur.execute("SELECT COALESCE(sum(stamps),0) FROM credits WHERE owner=?",(self.owner,)).fetchone()[0]
        counts=cur.execute(f"""SELECT count(*),count(*) FILTER(WHERE state='spent'),
             count(*) FILTER(WHERE ts>=?),count(*) FILTER(WHERE ts>=?)
             FROM postage WHERE owner=? AND state IN {ACTIVE}""",
             (int(day.timestamp()),int(month.timestamp()),self.owner)).fetchone()
        plan=self._plan(cur)
        return dict(tier=plan['tier'],paused=bool(plan['paused']),price=CENTS,upgrade=IPV4_CENTS,
                    available=total-counts[0],spent=counts[1],held=counts[0]-counts[1],
                    today=counts[2],month=counts[3],daily=DAILY,monthly=MONTHLY,
                    reset=int((day+dt.timedelta(days=1)).timestamp()))
    def status(self):
        with self.tx() as cur:
            snap=self._snapshot(cur)
            snap['history']=[dict(r) for r in cur.execute(
              "SELECT item,state,ts,route FROM postage WHERE owner=? ORDER BY ts DESC, rowid DESC LIMIT 30",(self.owner,))]
            return snap
    def reserve(self,item,digest,expected_route):
        with self.tx() as cur:
            prior=cur.execute("SELECT * FROM postage WHERE owner=? AND item=?",(self.owner,item)).fetchone()
            if prior and prior["state"]!="released":
                raise PolicyError("Already submitted. Refresh to see its status.")
            summary=self._snapshot(cur)
            if summary["paused"]: raise PolicyError("Hosted sending is paused.")
            if summary["tier"]!=expected_route: raise PolicyError("Route changed. Review again.")
            if summary["month"]>=MONTHLY: raise PolicyError("Monthly limit reached for this owner.")
            if summary["today"]>=DAILY: raise PolicyError("Daily limit reached for this owner.")
            if summary["available"]<1: raise PolicyError("Add test stamps before sending.")
            cur.execute("INSERT OR REPLACE INTO postage VALUES(?,?,?,'reserved',?,?)",
                        (self.owner,item,digest,int(self.now()),expected_route))
    def forward(self,item,digest):
        # A shared outbound relay accepts a single exact, pre-reserved message.
        with self.tx() as cur:
            if self._plan(cur)['paused']: return False
            return bool(cur.execute("""UPDATE postage SET state='forwarding' WHERE owner=? AND item=?
                 AND state='reserved' AND digest=? AND route='shared' AND ts>=?""",
                 (self.owner,item,digest,int(self.now())-120)).rowcount)
    def settle(self,item,stage):
        # A local UI deadline is not a delivery decision. In particular a
        # slow relay must still be able to claim a live reservation.
        if stage in ("sending","queued"): return
        outcome={"accepted":"spent","failed":"released","rejected":"released"}.get(stage,"held")
        with self.tx() as cur:
            cur.execute("""UPDATE postage SET state=? WHERE owner=? AND item=?
                           AND state IN ('reserved','forwarding','held')""",(outcome,self.owner,item))
    def reconcile(self,rows,restart=False):
        known={x["uid"]:x["stage"] for x in rows}
        with self.tx() as cur:
            items=cur.execute("""SELECT item,state FROM postage WHERE owner=?
               AND state IN ('reserved','forwarding','held')""",(self.owner,)).fetchall()
        finished=[]
        for row in items:
            stage=known.get(row["item"])
            if stage in ("review","discarded") and row["state"] in ("held","reserved"):
                # The durable transition to sending did not take place.
                stage="rejected"
            if stage in ("accepted","failed","rejected","uncertain") or (restart and stage is None):
                self.settle(row["item"],stage)
                finished.append(row["item"])
        return finished

    def recover(self,rows):
        return self.reconcile(rows,restart=True)

def digest(mailbox,item,peer,subject,body,parent="",bundle=""):
    """Match the vane's exact immutable pre-MIME frame."""
    domain=mailbox.split("@",1)[1]
    lines=([f"In-Reply-To: {parent}"] if parent else [])+[
        "From: "+mailbox,"To: "+peer,f"Message-ID: <mail-{item}@{domain}>",
        "Subject: "+subject,"MIME-Version: 1.0",
        "Content-Type: "+(MULTI if bundle else "text/plain; charset=utf-8"),
        "Content-Transfer-Encoding: "+("7bit" if bundle else "base64"),"",bundle or body,"."]
    return hashlib.sha256("\r\n".join(lines).encode("utf-8")).hexdigest()

def permit(file,route,proof,sender,recipient,ttl=45):
    # This private file never enters the pier. Atomically publish a 0600
    # complete grant without overwriting another request.
    if route not in ("shared","dedicated") or any(ch.isspace() for ch in sender+recipient):
        raise PolicyError("Invalid grant.")
    data=f"{'S' if route=='shared' else 'D'} {int(time.time())+ttl} {proof} {sender} {recipient}\n".encode("ascii")
    file=Path(file)
    tmp=file.with_name("permit-"+secrets.token_hex(10))
    with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try: os.link(tmp,file)
    finally: tmp.unlink()
