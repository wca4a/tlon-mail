import base64
from email.message import EmailMessage
from email import policy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hosting.ledger import digest
from protocol import files
from protocol.message import Reject, read_wire, submit


class FileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.item = dict(name="file ü.bin", type="application/octet-stream", data="AAEC")
        self.meta, self.sample = files.upload(self.item)

    def test_roundtrip_and_hashes(self):
        for count in (1, 8):
            values = [(self.meta, self.sample)] * count
            body = "A ☕\n.\n\nLast line\n"
            raw = files.multipart(body, values)
            self.assertLessEqual(max(map(len, raw.split(b"\r\n"))), 998)
            self.assertFalse(any(line.startswith(b".") for line in raw.split(b"\r\n")))
            message = b"Content-Type: " + files.MULTI.encode() + b"\r\n\r\n" + raw
            shown = read_wire(message)
            self.assertEqual(shown["body"], body)
            self.assertEqual(shown["attachments"], [self.meta] * count)
            key = files.store(self.dir, raw)
            self.assertEqual(key, files.store(self.dir, raw))
            row = dict(files=files.manifest(shown["attachments"]), bundle=key, body=body)
            self.assertEqual(files.bundled(self.dir, row), values)
            for change in (dict(files="[]"), dict(body="Changed")):
                with self.assertRaises(Reject):
                    files.bundled(self.dir, dict(row, **change))

    def test_bad_uploads(self):
        for invalid in [dict(name="../file"), dict(name="a\r\nBcc: value"), dict(name="."),
                        dict(name="x" * 151), dict(name="file\u202etxt.exe"), dict(type="text/html;foo"),
                        dict(type="message/rfc822"), dict(type="multipart/mixed"),
                        dict(data="YWJj@"), dict(size=1), dict(sha256="1"*64)]:
            with self.subTest(invalid=invalid), self.assertRaises(Reject):
                files.upload(dict(self.item, **invalid))
        with self.assertRaises(Reject):
            files.multipart("foo", [(self.meta, self.sample)] * 9)
        with self.assertRaises(Reject):
            files.multipart("foo", [(self.meta, b"x"*files.MAX_FILES_BYTES), (self.meta, self.sample)])

    def test_storage_integrity(self):
        key = files.store(self.dir, self.sample)
        for value in ["../foo", key.upper(), "", "a"*64]:
            with self.assertRaises(Reject):
                files.load(self.dir, value)
        (self.dir / key).write_bytes(b"changed")
        with self.assertRaises(Reject):
            files.load(self.dir, key)
        with self.assertRaises(Reject):
            files.store(self.dir, self.sample)
        (self.dir / key).unlink()
        (self.dir / key).symlink_to("other")
        with self.assertRaises(Reject):
            files.load(self.dir, key)

    def test_inline_and_html_are_inert(self):
        msg = EmailMessage(policy=policy.SMTP)
        msg.set_content("<style>never</style><p>read me</p><script>never</script>", subtype="html")
        msg.add_related(self.sample, maintype="image", subtype="png", cid="<image@example.test>",
                        disposition="inline", filename="../../photo.png")
        result = read_wire(msg.as_bytes())
        self.assertEqual(result["body"], "read me")
        self.assertEqual(result["attachments"][0]["name"], "photo.png")
        self.assertEqual(result["attachments"][0]["sha256"], files.sha(self.sample))

    def test_proof_includes_file_content(self):
        args = ("scout@sampel-palnet.bots.test", "out-1", "maya@garden.test", "Sub", "Body")
        self.assertNotEqual(digest(*args, bundle="0"*64), digest(*args, bundle="1"*64))
        self.assertNotEqual(digest(*args), digest(*args, bundle="1"*64))

    def test_local_deadline_is_not_a_receipt(self):
        class Planet:
            def command(self, *args, **kw):
                return "submitted"

            def snapshot(self):
                return dict(letters=[dict(uid="draft", box="scout", stage="sending")])
        with patch("protocol.message.time.monotonic", side_effect=[0, 5]):
            self.assertEqual(submit(Planet(), "scout", "draft", {}), "sending")
