"""Check local bind permission without starting a listener or modifying the system."""
import socket


def main():
    for addr, family in [("127.0.0.1", socket.AF_INET), ("::1", socket.AF_INET6)]:
        for port in (25, 587, 993, 2525, 1587, 8787):
            try:
                with socket.socket(family, socket.SOCK_STREAM) as sock:
                    sock.bind((addr, port))
            except OSError as exc:
                print(addr, port, exc)
            else:
                print(addr, port, "bind OK")


if __name__ == "__main__":
    main()
