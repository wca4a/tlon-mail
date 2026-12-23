"""SMTP test client for the pinned MX records."""
import contextlib
import socket
import smtplib
import ssl

@contextlib.contextmanager
def client(ip,port,cert):
    if ip not in ("127.0.0.1","::1"): raise ValueError("Loopback only.")
    context=ssl.create_default_context(cafile=str(cert))
    # Verify the MX DNS name, including through a dedicated IPv4-to-IPv6
    # TCP mapping. The fixture resolves that name to its pinned loopback IP.
    class MX(smtplib.SMTP):
        def _get_socket(self,host,port,timeout):
            if host!=cert.stem: raise ValueError("Unexpected MX")
            return socket.create_connection((ip,port),timeout=timeout)
    smtp=MX(cert.stem,port,local_hostname="mx.lab.test",timeout=12)
    try:
        smtp.ehlo()
        smtp.starttls(context=context)
        smtp.ehlo()
        smtp.sock.settimeout(180)  # final DATA may include a durable large write
        yield smtp
    finally:
        smtp.close()

