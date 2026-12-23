"""Check SMTP greeting and verified STARTTLS. Never submit an envelope or message."""
import argparse
import datetime
import ipaddress
import json
import smtplib
import socket
import ssl
import subprocess
import sys

from check_dns import hostname, routes


class Peer(smtplib.SMTP):
    """Keep the MX hostname for TLS while selecting one address family."""

    def __init__(self, addr, result, **kwargs):
        self.addr = addr
        self.result = result
        super().__init__(**kwargs)

    def _get_socket(self, host, port, timeout):
        self.result["phase"] = "connect"
        sock = socket.create_connection((str(self.addr), port), timeout=timeout)
        self.result.update(phase="greeting", source_ip=sock.getsockname()[0],
                           source_port=sock.getsockname()[1], peer_ip=sock.getpeername()[0],
                           peer_port=sock.getpeername()[1])
        return sock


def check(host, addr, helo):
    address = ipaddress.ip_address(addr)
    if not address.is_global or address.is_multicast or address.is_reserved:
        raise ValueError("The selected MX must have a public unicast address")
    row = dict(mx=host, selected_ip=addr, probe="network-only", family=f"IPv{address.version}", mail_submitted=False,
               time=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
    try:
        with Peer(address, row, host=host, port=25, local_hostname=helo, timeout=11) as peer:
            # smtplib's constructor only returns on a 220 greeting.
            row.update(banner=220, phase="ehlo")
            row["ehlo"] = peer.ehlo()[0]
            if row["ehlo"] != 250 or not peer.has_extn("starttls"):
                row["error"] = "No successful EHLO with STARTTLS"
                return row
            row["phase"] = "starttls"
            row["starttls"] = peer.starttls(context=ssl.create_default_context())[0]
            row.update(tls=peer.sock.version(), phase="post_tls_ehlo")
            row["after_tls_hello"] = peer.ehlo()[0]
            if row["after_tls_hello"] == 250:
                row["phase"] = "verified"
            else:
                row["error"] = "Post-TLS EHLO failed"
    except (OSError, smtplib.SMTPException) as exc:
        row["error"] = type(exc).__name__ + ": " + str(exc)[:160]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--helo", required=True, type=hostname, help="Your actual pilot mail hostname")
    parser.add_argument("--m365-domain", required=True, type=hostname,
                        help="Authorized Microsoft 365 domain, without a mailbox name")
    parser.add_argument("--ipv4", action="store_true", help="Also check IPv4")
    args = parser.parse_args()
    targets = [("gmail.com", ".google.com"), (args.m365_domain, ".mail.protection.outlook.com")]
    checks = []
    for domain, suffix in targets:
        mx = routes(domain)[0]
        if not mx["host"].endswith(suffix):
            raise ValueError(f"Expected a provider-managed mail host for {domain}. Check DNS manually.")
        for kind in (["AAAA", "A"] if args.ipv4 else ["AAAA"]):
            if mx[kind]:
                checks.append(check(mx["host"], mx[kind][0], args.helo))
            else:
                checks.append(dict(mx=mx["host"], phase="dns", mail_submitted=False,
                                   error=f"No {kind} address"))
    print(json.dumps(checks, indent=2))
    return int(any(c["phase"] != "verified" or "error" in c for c in checks))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
