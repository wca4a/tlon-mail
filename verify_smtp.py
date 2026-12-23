"""Exercise the actual vane and native driver against a controlled loopback MX."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import socket
import ssl
import tempfile
import threading
import time

from office import Office
from protocol.delivery import client
from protocol.message import Reject, find, verify_wire
from protocol.planets import Pair, GARDEN, HOSTED


@contextmanager
def planet_up(p):
    try:
        p.start()
        p.ready()
        yield p
    except Exception:
        if p.log.exists():
            print(p.log.read_text(errors="replace")[-1400:])
        raise
    finally:
        p.stop()


def fixture(listener, tls, address, scenario, wait=None):
    raw, source = listener.accept()
    assert source[0] == address
    with raw:
        raw.settimeout(45)

        def send(sock, reply):
            sock.sendall(reply.encode("ascii") + b"\r\n")

        def line(reader, prefix):
            got = reader.readline()
            assert got.startswith(prefix.encode()), (scenario, prefix, got[:40])

        send(raw, "220-mx.garden.test ESMTP\r\n220 Service ready")
        with raw.makefile("rb") as reader:
            line(reader, "EHLO ")
            if scenario in ("malformed", "missing", "too-many"):
                send(raw, {"malformed": "250-mx.garden.test\r\n550 STARTTLS",
                           "missing": "250-mx.garden.test\r\n250 XSTARTTLS",
                           "too-many": "250-X\r\n" * 64 + "250 STARTTLS"}[scenario])
                line(reader, "QUIT")
                return b""
            send(raw, "250-mx.garden.test\r\n250-SIZE 10485760\r\n250-sTaRtTlS\r\n250 HELP")
            line(reader, "STARTTLS")
        send(raw, "220 Begin TLS")
        with tls.wrap_socket(raw, server_side=True) as conn, conn.makefile("rb") as reader:
            line(reader, "EHLO ")
            send(conn, "250-mx.garden.test\r\n250-8BITMIME\r\n250 SIZE 10485760")
            line(reader, "MAIL FROM:")
            send(conn, "250")
            line(reader, "RCPT TO:")
            if scenario in ("451", "550"):
                send(conn, scenario + " Recipient unavailable")
                line(reader, "QUIT")
                return b""
            send(conn, "250 OK")
            line(reader, "DATA")
            send(conn, "354 Send message")
            rows = []
            while True:
                row = reader.readline()
                if row == b".\r\n":
                    break
                assert row and row.endswith(b"\r\n") and len(row) <= 1000
                rows.append(row)
            if wait:
                wait[0].set()
                assert wait[1].wait(35)
            if scenario != "lost":
                send(conn, "250-Stored\r\n250 OK")
                line(reader, "QUIT")
            return b"".join(rows)


def verify(root, build, ipv4=False):
    pair = Pair(root, build, standalone=True, ipv4_peer=ipv4)
    office = Office(pair)
    p, mx = pair["hosted"], pair["garden"]
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(mx.cert, mx.key)

    def draft(name, box="scout"):
        fields = dict(to="maya@" + GARDEN, box=box, subject=name, body="Test body", request="request-" + name)
        res = office.request(dict(fields, op="draft"))
        return dict(fields, op="send", uid=res["uid"], confirm="send-once", price=0, version="1")

    def row(job):
        return find(p.snapshot()["letters"], job["box"], job["uid"])

    def until(job, expected):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            receipt = row(job)
            if receipt["stage"] == expected:
                return receipt
            time.sleep(.1)
        raise AssertionError((job["subject"], receipt["stage"], expected, receipt["smtpCode"]))

    with socket.socket(socket.AF_INET if ipv4 else socket.AF_INET6) as listener, \
            ThreadPoolExecutor(max_workers=2) as pool, planet_up(p):
        listener.bind((mx.ip, mx.port))
        listener.listen(4)
        listener.settimeout(30)
        for name in ("scout", "quill"):
            office.policy("hosted", name, "bot", "review")

        def peer(scenario, wait=None):
            return pool.submit(fixture, listener, tls, mx.ip, scenario, wait)

        for case, expected, phase, code in [
                ("normal", "accepted", "commit", "250"),
                ("451", "failed", "dest", "451"),
                ("550", "failed", "dest", "550"),
                ("malformed", "failed", "hello", "malformed"),
                ("missing", "failed", "hello", "no-starttls"),
                ("too-many", "failed", "hello", "malformed"),
                ("lost", "uncertain", "commit", "disconnect")]:
            job = draft(case)
            result = peer(case)
            office.request(job)
            wire = result.result(timeout=35)
            receipt = until(job, expected)
            assert (receipt["smtpPhase"], receipt["smtpCode"]) == (phase, code), receipt
            if wire:
                assert verify_wire(wire, HOSTED, p.public) and b"MIME-Version: 1.0\r\n" in wire
            print("PASS", mx.ip, case, expected, phase, code, flush=True)
            if ipv4:
                return
        # Lost final acknowledgments cannot be reopened or resubmitted.
        for op in ("draft", "send"):
            try:
                office.request(dict(job, op=op))
            except Reject:
                pass
            else:
                raise AssertionError("An uncertain delivery was retried")

        with client(p.ip, p.port, p.cert) as conn:
            assert conn.mail("maya@" + GARDEN, options=["SIZE=2097153"])[0] == 552
            assert conn.mail("maya@" + GARDEN)[0] == 250
            assert conn.rcpt("scout@" + HOSTED)[0] == 250
            office.policy("hosted", "scout", "bot", "off")
            office.policy("hosted", "scout", "bot", "review")
            assert conn.data(b"Subject: Revoked\r\n\r\nTest\r\n")[0] == 451
            assert not any(r["stage"] == "inbox" for r in p.snapshot()["letters"])
        print("PASS SIZE refusal and policy changed after RCPT", flush=True)

        for cancel in (False, True):
            a = draft("slow-" + str(cancel))
            b = draft("waiting-" + str(cancel), "quill")
            waiting, release = threading.Event(), threading.Event()
            first = peer("slow", (waiting, release))
            try:
                assert office.request(a)["stage"] == "sending"
                assert waiting.wait(15)
                assert office.request(b)["stage"] == "queued"
                if cancel:
                    office.policy("hosted", "quill", "bot", "off")
                    office.policy("hosted", "quill", "bot", "review")
                else:
                    second = peer("second")
            finally:
                release.set()
            assert verify_wire(first.result(timeout=30), HOSTED, p.public)
            until(a, "accepted")
            if cancel:
                assert until(b, "failed")["smtpCode"] == "policy-changed"
            else:
                assert verify_wire(second.result(timeout=30), HOSTED, p.public)
                until(b, "accepted")
            print("PASS delayed receipt and", "permission recheck" if cancel else "FIFO second delivery", flush=True)
        # Stop the actual sender after handing off DATA but before the MX
        # replies. Its queued sibling has not reached the network at all.
        active = draft("restart-during-data")
        queued = draft("restart-while-waiting", "quill")
        waiting, release = threading.Event(), threading.Event()
        stopped = peer("lost", (waiting, release))
        try:
            assert office.request(active)["stage"] == "sending" and waiting.wait(15)
            assert office.request(queued)["stage"] == "queued"
            p.stop()
        finally:
            release.set()
        assert verify_wire(stopped.result(timeout=20), HOSTED, p.public)
        p.start()
        p.ready()
        assert until(active, "uncertain")["smtpCode"] == "restart"
        assert until(queued, "failed")["smtpCode"] == "restart"
        print("PASS restart during DATA preserves uncertainty and cancels the queued approval", flush=True)
        listener.settimeout(.35)
        try:
            extra, _ = listener.accept()
        except socket.timeout:
            pass
        else:
            extra.close()
            raise AssertionError("Unexpected dial after cancellation")
    with planet_up(p):
        assert row(job)["stage"] == "uncertain"
        assert row(a)["stage"] == "accepted" and row(b)["smtpCode"] == "policy-changed"
        print("PASS terminal and ambiguous receipts persist across restart", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    os.umask(0o077)
    build = Path(os.getenv("LAB_BUILD", Path(__file__).parent / "runtime"))
    for v4 in (False, True):
        with tempfile.TemporaryDirectory(prefix="mx-") as state:
            verify(Path(state), build, v4)
