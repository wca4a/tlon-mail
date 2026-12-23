"""One frozen, owner-approved message and one permit per hosted send."""
import threading

from protocol.message import approval, check, box_id, submit, Reject
from protocol.planets import HOSTED
from .ledger import digest, permit, CENTS


class Outbound:
    def __init__(self, planet, ledger):
        self.planet = planet
        self.ledger = ledger
        self.lock = threading.RLock()
        check(planet.domain == HOSTED, "Only use this adapter with the hosted fixture.")

    def reconcile(self, rows):
        with self.lock:
            for uid in self.ledger.reconcile(rows):
                self.planet.pair.permit_path(uid).unlink(missing_ok=True)

    def send(self, box, data):
        box = box_id(box)
        check(data.get("price") == CENTS, "Review the current price before sending.")
        uid = data["uid"]
        mailbox = box + "@" + HOSTED
        with self.lock:
            self.reconcile(self.planet.snapshot()["letters"])
            payload = approval(self.planet, box, data)
            route = data.get("tier")
            proof = digest(mailbox, uid, payload["to"], payload["subject"],
                           payload["body"], payload["parent"], payload["bundle"])
            grant = self.planet.pair.permit_path(uid)
            self.ledger.reserve(uid, proof, route)
            stage = "rejected"
            try:
                permit(grant, route, proof, mailbox, payload["to"], ttl=120)
                stage = "uncertain"
                stage = submit(self.planet, box, uid, payload)
                return stage
            except Reject:
                stage = "rejected"
                raise
            finally:
                if stage not in ("queued", "sending"):
                    grant.unlink(missing_ok=True)
                self.ledger.settle(uid, stage)
