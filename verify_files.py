"""Test stored wires, signed MIME, wallet timing and portable mail on fresh piers."""
import base64
from copy import deepcopy
from email import policy
from email.message import EmailMessage
import http.client
import json
import os
from pathlib import Path
import random
import tempfile
import threading
import time
from unittest.mock import patch

from hosting.network import Session
from protocol.files import MAX_FILES_BYTES, sha, parse, unpack
from protocol.message import find, verify_wire
from protocol.planets import HOSTED, GARDEN
from server import running


def api_client(server, token=None):
    def api(op, code=200, **params):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=75)
        try:
            req = json.dumps(dict(op=op, **params), ensure_ascii=False).encode("utf-8")
            c.request("POST", "/api", req, {"Content-Type": "application/json",
                      "Authorization": "Bearer " + (token or server.owner)})
            res = c.getresponse()
            data = json.load(res)
            assert res.status == code, (op, res.status, data.get("error"))
            return data
        finally:
            c.close()
    return api


def fixture(data, name="report.bin"):
    return dict(name=name, type="application/octet-stream", data=base64.b64encode(data).decode())


def download(api, scope, row, expected, index=0):
    a = row["attachments"][index]
    result = api("attachment", scope=scope, box=row["box"], uid=row["uid"], index=index, sha256=a["sha256"])
    assert result["size"] == len(expected) and a["sha256"] == sha(expected)
    assert base64.b64decode(result["data"], validate=True) == expected


def status(api, scope, draft, expected):
    until = time.monotonic() + 200
    while time.monotonic() < until:
        snap = api("snapshot", scope=scope)
        receipt = find(snap["letters"], draft["box"], draft["uid"])
        if receipt["stage"] not in ("sending", "queued"):
            assert receipt["stage"] == expected, (expected, receipt["stage"], receipt["smtpPhase"], receipt["smtpCode"])
            return snap
        time.sleep(.5)
    raise AssertionError("No final SMTP receipt")


def prepare(api, files, request, scope="hosted", box="scout", **changes):
    msg = dict(box=box, scope=scope, to="maya@" + GARDEN if scope == "hosted" else "scout@" + HOSTED,
               subject="Report ✓", parent="<thread@garden.test>", body="Hello,\n\nAttached. ☕",
               request=request, attachments=files)
    msg.update(changes)
    result = api("draft", **msg)
    row = find(result["letters"], box, result["uid"])
    plan = result.get("plan")
    return dict(msg, uid=row["uid"], version=row["version"], confirm="send-once",
                price=plan["price"] if plan else 0, tier=plan["tier"] if plan else None,
                attachments=row["attachments"])


def examples(svc):
    for n, style in enumerate(("mixed alternatives", "html only")):
        msg = EmailMessage(policy=policy.SMTP)
        msg["From"] = "Maya <maya@" + GARDEN + ">"
        msg["To"] = "scout@" + HOSTED
        msg["Message-ID"] = f"<synthetic-{n}@{GARDEN}>"
        msg["Subject"] = style
        for i in range(24):
            msg["Received"] = f"from mx{i}.example.test by next.example.test with ESMTP id synthetic"
        html = "<html><head><style>hidden</style></head><body><p>Visible text</p>" + \
               "<script>secret</script><img src='https://blocked.invalid/image'>" + "x" * 20000 + "</body></html>"
        if n:
            msg.set_content(html, subtype="html", cte="quoted-printable")
        else:
            msg.set_content("Plain alternative\n")
            msg.add_alternative(html, subtype="html", cte="base64")
        msg.add_attachment(b"fixture", maintype="application", subtype="octet-stream", filename="../safe.bin")
        raw = msg.as_bytes()
        assert len(raw) > 16384 and raw.count(b"\r\n") > 256
        svc.network.ingress("maya@" + GARDEN, "scout@" + HOSTED, raw, ipv4=bool(n))
        rows = [r for r in svc.snapshot("hosted")["letters"] if r["subject"] == style]
        assert len(rows) == 1 and rows[0]["attachments"][0]["name"] == "safe.bin"
        assert rows[0]["body"].startswith("Visible text" if n else "Plain alternative")
        assert not any(x in rows[0]["body"] for x in ("secret", "hidden", "blocked.invalid"))
        p = svc.pair["hosted"]
        assert p.raw(find(p.snapshot()["letters"], "scout", rows[0]["uid"])) == raw
    print("PASS two synthetic long-header HTML/alternative envelopes, byte-exact storage and text-only view")


def suite(root, build):
    big = random.Random(7427).randbytes(MAX_FILES_BYTES)
    small = bytes(range(256)) * 48
    with running(root, build, examples=False) as server:
        api, svc = api_client(server), server.office
        for box in ("scout", "quill"):
            api("policy", box=box, kind="bot", mode="review")
        api("policy", box="maya", scope="garden", kind="human", mode="review")
        api("fund", confirm="test-only", request="test-stamps")
        examples(svc)
        bot = api_client(server, api("grant", box="scout")["token"])
        files = [fixture(small, "résumé 01.bin"), fixture(b"", "empty.dat")]
        proposal = prepare(bot, files, "first-file")
        proposal.update(price=50, tier="shared")
        assert proposal["attachments"][0]["sha256"] == sha(small)
        for op in ("attachment", "export", "import", "send"):
            bot(op, 409, box="scout")
        before = set(svc.pair["hosted"].blobs.iterdir())
        bot("draft", 409, **dict(proposal, uid="", body="Changed", attachments=files))
        assert set(svc.pair["hosted"].blobs.iterdir()) == before
        for changed in [[], proposal["attachments"][::-1],
                        [dict(proposal["attachments"][0], name="changed.bin"), proposal["attachments"][1]],
                        [dict(proposal["attachments"][0], sha256="0" * 64), proposal["attachments"][1]]]:
            api("send", 409, **dict(proposal, attachments=changed))
        assert svc.ledger.status()["held"] == 0
        reviewed = api("draft", **dict(proposal, body="Approved with edits"))
        proposal.update(body="Approved with edits", version="2")
        assert not any(x["uid"] == proposal["uid"] for x in bot("snapshot")["letters"])
        bot("draft", 409, **dict(proposal, uid="", request="different-id", attachments=files))
        download(api, "hosted", find(reviewed["letters"], "scout", proposal["uid"]), small)
        print("PASS scoped bot upload, owner-only files, changed files rejected and owner edits remain private")

        # Stop before the shared relay claims the grant. The local wait ends
        # while the SMTP server still has a legitimate live transaction.
        original = svc.network.authorize
        reached, release = threading.Event(), threading.Event()

        def delayed(*args):
            reached.set()
            assert release.wait(35)
            return original(*args)

        bad = prepare(api, files, "missing-rcpt", box="quill", to="missing@" + GARDEN)
        reply = Session.reply
        refusing, finish = threading.Event(), threading.Event()

        def late_failure(self, line):
            if self.is_relay and line.startswith("550"):
                refusing.set()
                assert finish.wait(35)
            return reply(self, line)

        with patch.object(svc.network, "authorize", delayed), patch.object(Session, "reply", late_failure):
            try:
                try:
                    result = api("send", **proposal)
                    assert result["stage"] == "sending" and reached.wait(15)
                    assert result["plan"]["history"][0]["state"] == "reserved"
                    assert api("send", 409, **proposal)["stage"] == "sending"
                    second = api("send", **bad)
                    assert second["stage"] == "queued" and second["plan"]["held"] == 2
                    assert api("send", 409, **bad)["stage"] == "queued"
                finally:
                    release.set()
                plan = status(api, "hosted", proposal, "accepted")["plan"]
                assert plan["spent"] == plan["held"] == 1 and refusing.wait(15)
                assert api("send", 409, **proposal)["stage"] == "accepted"
                recipient = api("snapshot", scope="garden")["letters"]
                assert len(recipient) == 1 and recipient[0]["body"] == proposal["body"]
                download(api, "garden", recipient[0], small)
                download(api, "garden", recipient[0], b"", 1)
                b = svc.pair["garden"]
                raw = b.raw(b.snapshot()["letters"][0])
                assert verify_wire(raw, HOSTED, svc.pair["hosted"].public)
                assert not verify_wire(raw.replace(b"empty.dat", b"other.dat"), HOSTED, svc.pair["hosted"].public)
                print("PASS two hosted approvals, delayed relay claim, signed MIME, one spend and no duplicate")
            finally:
                finish.set()
            plan = status(api, "hosted", bad, "failed")["plan"]
        assert api("send", 409, **bad)["smtpCode"] == "550"
        assert plan["today"] == plan["spent"] == 1 and plan["held"] == 0
        print("PASS late refusal restores the stamp and daily allowance without restart")
        # A failed send is reopened under a fresh ID. The original is kept.
        retry = prepare(api, bad["attachments"], "corrected", box="quill", retryOf=bad["uid"])
        assert retry["uid"] != bad["uid"]
        api("send", **retry)
        assert status(api, "hosted", retry, "accepted")["plan"]["spent"] == 2
        assert len(api("snapshot", scope="garden")["letters"]) == 2

        # No text part is required from the owner when a file is present.
        only = prepare(api, [fixture(small)], "file-only", "garden", "maya", body="", subject="File alone")
        api("send", **only)
        status(api, "garden", only, "accepted")
        received = next(r for r in api("snapshot")["letters"] if r["subject"] == only["subject"])
        assert received["body"] == ""
        download(api, "hosted", received, small)
        print("PASS attachment-only message over direct SMTP")

        job = prepare(api, [fixture(big)], "full-size", "garden", "maya")
        for invalid in ("removed", "renamed", "version"):
            changed = deepcopy(job)
            if invalid == "removed": changed["attachments"] = []
            if invalid == "renamed": changed["attachments"][0]["name"] = "other"
            if invalid == "version": changed["version"] = "42"
            api("send", 409, **changed)
        api("draft", 409, **dict(job, uid="", request="too-large", attachments=[fixture(big + b"1")]))
        api("draft", 409, **dict(job, uid="", body="change", attachments=[fixture(big)]))
        api("send", **job)
        status(api, "garden", job, "accepted")
        assert api("send", 409, **job)["stage"] == "accepted"
        a = svc.pair["hosted"]
        snap = a.snapshot()
        assert len(json.dumps(snap)) < 32000 and all("raw" not in r for r in snap["letters"])
        inbox = [r for r in api("snapshot")["letters"] if r["stage"] == "inbox" and r["subject"] == job["subject"]]
        assert len(inbox) == 1
        download(api, "hosted", inbox[0], big)
        raw = a.raw(find(snap["letters"], "scout", inbox[0]["uid"]))
        assert verify_wire(raw, GARDEN, b.public)
        assert unpack(parse(raw))[0][1] == big
        print("PASS IPv6 native 1 MiB signed attachment", len(raw), "wire bytes,", len(json.dumps(snap)), "snapshot bytes")
        draft = prepare(api, [fixture(small)], "unsent-draft")
        api("policy", box="retired", kind="bot", mode="off")
        archive = api("export")["archive"]
        assert "plan" not in archive and "objects" in archive
    with running(root, build, examples=False, standalone=True) as server:
        api = api_client(server)
        assert api("export")["archive"] == archive
        assert api("import", archive=archive)["imported"] == 0
        download(api, "hosted", inbox[0], big)
        download(api, "garden", find(api("snapshot", scope="garden")["letters"], "maya", job["uid"]), big)
        print("PASS attachment bytes and archives survive restart and removal of hosted service")
    return archive, draft, big


def restore(root, build, archive, draft, big):
    with running(root, build, examples=False, standalone=True) as server:
        api = api_client(server)
        bad = deepcopy(archive)
        bad["objects"][next(iter(bad["objects"]))] = "YQ=="
        api("import", 409, archive=bad)
        assert not api("snapshot")["boxes"]
        imported = api("import", archive=archive)
        assert imported["imported"] == len(archive["letters"])
        assert {b["id"]: b["mode"] for b in imported["boxes"]} == {
            "retired": "off", "quill": "receive", "scout": "receive"}
        api("grant", 409, box="retired")
        assert api("import", archive=archive)["imported"] == 0
        # Replay the previous release's unpaged, raw-wire JSON format.
        legacy = {k: archive[k] for k in ("planet", "domain", "boxes")}
        original = next(r for r in archive["letters"] if r["stage"] == "inbox" and "File alone" in r["raw"])
        row = {k: v for k, v in original.items() if k not in ("bundle", "wire", "files", "smtpCode", "smtpPhase")}
        row["uid"] = "legacy-1"
        legacy.update(version=1, letters=[row])
        migration = api("import", archive=legacy)
        assert migration["imported"] == 1 and api("import", archive=legacy)["imported"] == 0
        download(api, "hosted", migration["letters"][0], bytes(range(256)) * 48)
        print("PASS legacy raw-wire import and disabled mailbox preservation")
        assert not api("snapshot", scope="garden")["letters"]
        received = next(x for x in imported["letters"] if x["stage"] == "inbox" and x["subject"] == draft["subject"])
        download(api, "hosted", received, big)
        old = next(x for x in imported["letters"] if x["stage"] == "review")
        assert old["uid"] != draft["uid"] and old["author"] == "owner"
        api("policy", box="scout", kind="bot", mode="review")
        api("send", 409, **dict(draft, price=0, uid=old["uid"]))
        api("policy", box="maya", kind="human", mode="review", scope="garden")
        renewed = prepare(api, old["attachments"], "renewed-send", uid=old["uid"], version=old["version"])
        api("send", **renewed)
        status(api, "hosted", renewed, "accepted")
        assert len(api("snapshot", scope="garden")["letters"]) == 1
        print("PASS validated, idempotent import, fresh permissions, explicit reapproval, one restored delivery")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    os.umask(0o077)
    build = Path(os.getenv("LAB_BUILD", Path(__file__).parent / "runtime"))
    with tempfile.TemporaryDirectory(prefix="files-") as folder:
        exported = suite(Path(folder), build)
    with tempfile.TemporaryDirectory(prefix="restore-") as folder:
        restore(Path(folder), build, *exported)
