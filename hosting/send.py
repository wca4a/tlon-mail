"""Host-mediated external submission. Reject stale or duplicate owner approvals."""
import threading

from protocol.message import validate, check, box_id, find, submit
from protocol.planets import HOSTED,GARDEN
from .ledger import digest, permit, CENTS

class Outbound:
    def __init__(self,planet,ledger):
        self.planet=planet
        self.ledger=ledger
        self.lock=threading.RLock()
        self.grant=planet.pair.grant
        check(planet.domain==HOSTED,"Only use this adapter with the hosted fixture.")
    def send(self,box,data):
        box=box_id(box)
        check(data.get("price")==CENTS,"Review the current price before sending.")
        payload=validate(data,GARDEN)
        uid=data["uid"]
        mailbox=box+"@"+HOSTED
        with self.lock:
            snap=self.planet.snapshot()
            scope=next((r for r in snap["boxes"] if r["id"]==box),None)
            row=find(snap["letters"],box,uid)
            check(scope and scope["mode"]=="review" and scope["epoch"]==row["epoch"],
                  "Mailbox permissions changed. Save a new version to review.")
            check(row["stage"]=="review","Already submitted or no longer a draft.")
            check(all([row["version"]==data["version"],row["peer"]==payload["to"],
                       row["subject"]==payload["subject"],row["body"]==payload["body"],
                       row["parent"]==payload["parent"]]),"The draft changed. Review it again.")
            route=data.get("tier")
            proof=digest(mailbox,uid,payload["to"],payload["subject"],payload["body"],payload["parent"])
            self.ledger.reserve(uid,proof,route)
            stage="rejected"
            published=False
            try:
                permit(self.grant,route,proof,mailbox,payload["to"])
                published=True
                stage="uncertain"
                stage=submit(self.planet,box,uid,dict(payload,version=row["version"]))
                return stage
            finally:
                if published: self.grant.unlink(missing_ok=True)
                self.ledger.settle(uid,stage)
