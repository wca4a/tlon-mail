"""Offline coverage of the optional mail host diagnostics."""
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_dns
import reach


class Diagnostics(unittest.TestCase):
    def test_addresses_and_null_mx(self):
        def answer(line):
            return mock.Mock(stdout=";; status: NOERROR, id: 1\n" + line)
        with mock.patch.object(check_dns.subprocess, "run") as run:
            run.return_value = answer("example.org. 120 IN MX 5 mx.example.org.")
            self.assertEqual(check_dns.lookup("example.org", "MX"), [(5, "mx.example.org")])
            run.return_value = answer("example.org. 120 IN MX 0 .")
            with self.assertRaisesRegex(ValueError, "Null MX"):
                check_dns.lookup("example.org", "MX")
            run.return_value = answer("")
            self.assertEqual(check_dns.lookup("example.org", "AAAA"), [])

    def test_provider_and_address_scope(self):
        for val in ["me@example.org", "host", "-bad.tld", "one..two", "x.invalid:25"]:
            with self.assertRaises(ValueError):
                check_dns.hostname(val)
        for ip in ["::1", "192.0.2.1", "127.0.0.1", "10.1.1.1", "ff02::1"]:
            with self.assertRaises(ValueError):
                reach.check("mx.example.org", ip, "mail.example.org")

    def test_tls_handshake_has_no_envelope(self):
        class FakeTLS:
            def getsockname(self):
                return ("2001:db8::1", 12345, 0, 0)
            def getpeername(self):
                return ("2001:4860:4860::8888", 25, 0, 0)
            def version(self):
                return "TLSv1.3"
            def makefile(self, *args):
                return source
            def sendall(self, data):
                sent.append(data.split()[0].lower())
            def close(self):
                pass
        import io
        sent = []
        replies = (b"220-hello\r\n220 ready\r\n250-mx.example.org\r\n250-STARTTLS\r\n250 SIZE 5000000\r\n220 upgrade\r\n"
                   b"250-mx.example.org\r\n250 SIZE 5000000\r\n221 bye\r\n")
        source = io.BytesIO(replies)
        peer = FakeTLS()
        ctx = mock.MagicMock()
        ctx.wrap_socket.return_value = peer
        with mock.patch.object(socket, "create_connection", return_value=peer), \
             mock.patch.object(reach.ssl, "create_default_context", return_value=ctx):
            result = reach.check("mx.example.org", "2001:4860:4860::8888", "mail.example.org")
        self.assertEqual(sent, [b"ehlo", b"starttls", b"ehlo", b"quit"])
        self.assertEqual(result["phase"], "verified")
        self.assertIs(result["mail_submitted"], False)
        self.assertEqual((result["source_ip"],result["source_port"]),("2001:db8::1",12345))
        self.assertEqual((result["peer_ip"],result["peer_port"]),(result["selected_ip"],25))
        self.assertEqual(result["probe"],"network-only")
        ctx.wrap_socket.assert_called_once_with(peer, server_hostname="mx.example.org")

    def test_saved_results(self):
        root = Path(__file__).resolve().parents[1] / "docs" / "diagnostics"
        samples = json.loads((root / "mac-confirmed.json").read_text())
        self.assertEqual(len(samples), 4)
        self.assertTrue(all(r["phase"] == "connect" and not r["mail_submitted"] for r in samples))
        snapshot = json.loads((root / "mx-2026-12-18.json").read_text())
        for resolver in snapshot["resolvers"].values():
            targets = snapshot["domains"]["gmail.com"][resolver]
            self.assertEqual(len(targets), 5)
            self.assertTrue(all(r["AAAA"] and r["A"] for r in targets))
            for d in ["outlook.com", "hotmail.com", "live.com"]:
                self.assertTrue(all(r["A"] and not r["AAAA"] for r in snapshot["domains"][d][resolver]))


if __name__ == "__main__":
    unittest.main()
