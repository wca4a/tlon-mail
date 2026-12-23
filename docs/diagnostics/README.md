# Connectivity checks · December 18–19, 2026 UTC

These results describe one Mac and public DNS at the time of each check. The tests used no real mail content and submitted no messages.

| Observation | Result |
| --- | --- |
| [MX snapshot at 21:24 UTC](mx-2026-12-18.json) | Google Public DNS and Cloudflare agreed. All five Gmail MX hosts returned A and AAAA. Each consumer Outlook.com, Hotmail and Live MX host returned A only. |
| Selected Microsoft 365 tenant | Its MX returned four IPv4 and four IPv6 addresses. The tenant name and test mailbox addresses are omitted from this repository. |
| Local network | Private IPv4, link-local and unique-local IPv6, and no default IPv6 route. |
| [Initial SMTP connections](mac-initial.json) | The Gmail and consumer Outlook.com attempts timed out. |
| [Checks against both selected providers](mac-confirmed.json) | IPv4 and IPv6 TCP connections to Gmail and the chosen Microsoft 365 MX timed out before a greeting. No provider returned an SMTP rejection. The measurements do not identify where traffic stopped. |
| Loopback binds | The unprivileged Mac user could bind 2525, 1587 and 8787 on IPv4 and IPv6 loopback. Ports 25, 587 and 993 returned permission denied. No system services were reconfigured. |

## Repeat on an approved test host

Run from the repository root with Python 3.11+ and `dig`. The optional checks use the standard library. The Mac launchers do not run these checks.

```sh
python3 tools/portcheck.py
python3 tools/check_dns.py
```

The first command binds and closes loopback sockets without listening. The second queries only the four consumer domains above through Google Public DNS and Cloudflare. Both print results to the terminal.

For the provider handshake, set `PILOT_MX_HOST` to your actual mail hostname and `M365_TEST_DOMAIN` to the authorized Microsoft 365 domain. Keep the results private. An example address or an email address is inappropriate for either variable.

```sh
python3 tools/reach.py --helo "${PILOT_MX_HOST:?}" --m365-domain "${M365_TEST_DOMAIN:?}"
```

This uses the host's DNS resolver, selects the first preferred provider MX and one public IPv6 address, and tries TCP 25, EHLO, certificate-verified STARTTLS, a second EHLO and QUIT. Add `--ipv4` to compare both address families. The check sends no MAIL FROM, RCPT TO or DATA. It tests one route per provider and family. A failure may be specific to that route.

The Python probe labels each result `network-only`. It records the selected IP, connected local and peer socket addresses and ports when available. It never exercises Vere or Gall. A successful greeting and TLS exchange establish outbound reachability for that route. Compare the local source with what an external peer observes. Confirm the return path from an authorized external host before running the [four controlled mail threads](../hosted-pilot.md). Keep unsanitized data under `diagnostic-output/` outside version control.
