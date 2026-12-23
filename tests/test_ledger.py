"""No network, providers, clock waiting, or fake ships needed."""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import tempfile
from pathlib import Path
import unittest
from hosting.ledger import Ledger,PolicyError

class LedgerTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/"test.sqlite3"
        self.now=dt.datetime(2026,1,3,23,59,tzinfo=dt.timezone.utc).timestamp()
        self.b=Ledger(self.path,"owner",lambda:self.now)
    def reserve(self,item):
        self.b.reserve(item,"signed","shared")
    def test_hold_and_credits(self):
        with self.assertRaisesRegex(PolicyError,"stamps"): self.reserve("1")
        self.b.grant("one-credit-id")
        self.b.grant("one-credit-id")
        self.assertEqual(self.b.status()["available"],10)
        self.reserve("1")
        self.assertFalse(self.b.forward("1","wrong"))
        self.assertTrue(self.b.forward("1","signed"))
        self.assertFalse(self.b.forward("1","signed"))
        self.b.settle("1","uncertain")
        self.assertEqual(self.b.status()["held"],1)
        self.assertEqual(self.b.status()["spent"],0)
        self.b.recover([dict(uid="1",stage="accepted")])
        self.b.recover([dict(uid="1",stage="accepted")])
        self.assertEqual(self.b.status()["spent"],1)
        self.assertEqual(self.b.status()["held"],0)
        with self.assertRaisesRegex(PolicyError,"Already"): self.reserve("1")
    def test_active_then_late_receipt(self):
        self.b.grant("one-credit-id")
        for item,stage in [("1","accepted"),("2","failed")]:
            self.reserve(item)
            for pending in ("queued","sending"):
                self.b.settle(item,pending)
                self.b.reconcile([dict(uid=item,stage=pending)])
                self.assertEqual(self.b.status()["history"][0]["state"],"reserved")
            self.assertTrue(self.b.forward(item,"signed"))
            self.b.reconcile([dict(uid=item,stage=stage)])
            self.assertEqual(self.b.status()["held"],0)
        self.assertEqual(self.b.status()["today"],1)
        self.assertEqual(self.b.status()["spent"],1)

    def test_interrupted_approval(self):
        self.b.grant("one-credit-id")
        self.reserve("out-1")
        self.b.settle("out-1","uncertain")
        self.b.recover([dict(uid="out-1",stage="review")])
        self.assertEqual(self.b.status()["held"],0)
        self.reserve("out-1")
        self.b.recover([dict(uid="out-1",stage="uncertain")])
        self.assertEqual(self.b.status()["held"],1)
        with self.assertRaises(PolicyError): self.reserve("out-1")

    def test_atomic_parallel_limit(self):
        self.b.grant("one-credit-id")
        def attempt(i):
            try: self.reserve("draft-"+str(i))
            except PolicyError: return False
            return True
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt,range(32))),2)
        self.assertEqual(self.b.status()["available"],8)
        self.assertEqual(Ledger(self.path,"someone-else").status()["today"],0)
    def test_cost_recovers_on_failure(self):
        self.b.grant("one-credit-id")
        self.reserve("1")
        self.b.settle("1","failed")
        self.reserve("2")
        self.b.recover([dict(uid="2",stage="review")])
        self.assertEqual(self.b.status()["today"],0)
        self.assertEqual(self.b.status()["available"],10)
    def test_calendar_and_month(self):
        self.b.grant("two-packs-credits",20)
        for i in range(10):
            self.reserve(str(i))
            self.b.settle(str(i),"accepted")
            if i%2==1:
                with self.assertRaisesRegex(PolicyError,"limit"): self.reserve("extra")
                self.now+=86400
        self.assertEqual(self.b.status()["month"],10)
        with self.assertRaisesRegex(PolicyError,"Monthly"): self.reserve("11")
        self.now=dt.datetime(2026,2,1,tzinfo=dt.timezone.utc).timestamp()
        self.reserve("11")
        self.assertEqual(self.b.status()["month"],1)
    def test_billing_separate_from_route(self):
        self.b.grant("two-packs-credits")
        self.b.change("dedicated")
        with self.assertRaisesRegex(PolicyError,"Route"): self.reserve("one")
        self.b.pause(True)
        with self.assertRaisesRegex(PolicyError,"paused"): self.b.reserve("one","d","dedicated")
        self.b.pause(False)
        self.b.reserve("one","d","dedicated")
        self.assertFalse(self.b.forward("one","d"))
        self.b.settle("one","accepted")
        self.b.change("shared")
        self.assertEqual(self.b.status()["available"],9)
        self.assertEqual(self.b.status()["today"],1)

if __name__=="__main__": unittest.main()
