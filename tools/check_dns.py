"""Look up published MX, A and AAAA records. Print a snapshot to stdout."""
import datetime
import ipaddress
import json
import re
import subprocess
import sys


def hostname(value):
    name = value.lower().removesuffix(".")
    if not (1 < len(name) <= 253 and "." in name and
            all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in name.split("."))):
        raise ValueError("Expected a fully qualified DNS name")
    return name


def lookup(name, kind, resolver=None):
    name = hostname(name)
    args = ["dig", "+time=3", "+tries=2", "+noall", "+comments", "+answer"]
    if resolver:
        args.append("@" + str(ipaddress.ip_address(resolver)))
    text = subprocess.run(args + [name, kind], capture_output=True, text=True,
                          check=True, timeout=12).stdout
    if "status: NOERROR," not in text:
        raise ValueError(f"DNS error looking up {kind} for {name}")
    records = []
    for line in text.splitlines():
        if not line or line.startswith(";"):
            continue
        parts = line.split()
        if len(parts) < 5 or parts[3] != kind or hostname(parts[0]) != name:
            raise ValueError(f"Unexpected DNS answer for {name}. Check aliases manually.")
        if kind == "MX":
            if parts[5] == ".":
                raise ValueError(f"{name} advertises Null MX")
            records.append((int(parts[4]), hostname(parts[5])))
        else:
            ip = ipaddress.ip_address(parts[4])
            if ip.version != {"A": 4, "AAAA": 6}[kind]:
                raise ValueError(f"Unexpected address family for {name}")
            records.append(str(ip))
    if kind == "MX" and not records:
        raise ValueError(f"No explicit MX record for {name}")
    return sorted(records)


def routes(domain, resolver=None):
    return [dict(pref=pref, host=host, A=lookup(host, "A", resolver),
                 AAAA=lookup(host, "AAAA", resolver))
            for pref, host in lookup(domain, "MX", resolver)]


def main():
    domains = ["gmail.com", "outlook.com", "hotmail.com", "live.com"]
    resolvers = {"Google Public DNS": "8.8.8.8", "Cloudflare": "1.1.1.1"}
    result = dict(observed=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  resolvers=resolvers, domains={})
    for domain in domains:
        result["domains"][domain] = {ip: routes(domain, ip) for ip in resolvers.values()}
    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
