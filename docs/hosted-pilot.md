# Direct mail on one hosted planet

**Pilot goal.** Establish whether an opt-in bot can exchange mail directly with a controlled Gmail inbox and a controlled Microsoft 365 inbox. Start with IPv6 in both directions. Preserve the local lab for regression tests. The network checks and the Internet mail test are separate milestones.

## 1. Reserve the test environment

- [ ] Confirm one disposable planet, current owner, hosting cluster, host architecture, operator access and rollback plan. Keep it awake for the trial. Verify the current authorization before starting a test ship.
- [ ] Allocate one stable global IPv6 address. Route its TCP port 25 to that planet alone. An IP router can forward to an unprivileged Vere port while preserving the original client address. Terminate SMTP and STARTTLS in Vere. Confirm the same IPv6 address is used for egress after rescheduling.
- [ ] Confirm hosting policy allows public TCP 25 inbound and outbound, DNS lookups, reverse DNS and a dedicated mail hostname. An account login or a working HTTPS route supplies none of these by itself.
- [ ] Reserve an unused subdomain with permission to set MX, AAAA and TXT records. Obtain a certificate for its MX hostname and a separate DKIM key. Keep private keys and test addresses in operator-controlled storage. Leave existing personal and business mail untouched.
- [ ] Confirm the owner controls both external inboxes and can inspect delivery headers and junk folders. Keep test messages short and synthetic. Authorize only these exact recipients and the bot under test. Disable unattended sends.

**First stop/go decision.** Run the [non-delivery checks](diagnostics/README.md) from the proposed host or the planet's actual network namespace. A successful connection from an operator laptop only measures that laptop. Verify inbound routing with an authorized external IPv6 peer and a temporary, isolated SMTP listener that accepts no mail. Verify outbound STARTTLS to the current MX of each provider. Record the observed source address separately from the local socket address. A timeout before a greeting leaves the cause unresolved.

## 2. Close the implementation gaps

The current Apple silicon binary is for local testing. Build a matching Vere and Arvo for the host architecture. Deploy only to the approved test planet. Keep the fake-ship build and its safeguards intact.

| Area | What the lab does now | What the pilot needs |
| --- | --- | --- |
| [Vere driver](../protocol/vere/smtp.c) and [registration](../protocol/vere/register.patch) | Requires a fake ship and hard-coded loopback peers. Binds a matching loopback source, uses system roots plus lab certificates, and signs a fixed domain. | Explicit per-ship opt-in, a host-controlled listener and source IP, maintained TLS, certificate rotation, per-domain DKIM and enforced egress restrictions outside the ship. |
| [Arvo vane](../protocol/arvo/sys/vane/smtp.hoon) | Parses multiline SMTP replies before and after STARTTLS, supports SIZE and records failure phase and code. Two test domains and a 2 MiB limit. | Check representative, sanitized Gmail and Exchange MIME messages and real provider extension lists. Scope additional ESMTP parameters and size policy. Bound connections, storage and work before it enters the event log. |
| [Gall mailbox](../protocol/mail/app/mail.hoon) and [owner adapter](../protocol/planets.py) | Stores messages, files, permissions, a serialized queue and receipts. The test harness and [Khan thread](../protocol/mail-local.hoon) assume two fake identities. | Use an authenticated, single-planet owner flow and verified domain binding. Keep approval tied to the exact message, alias and permission generation. Restrict unknown recipients and third-party relaying. |
| Delivery | The controller pins the peer, the native signer uses a lab selector and the test controller reports individual outcomes. | Resolve MX by priority and AAAA at delivery time. Respect Null MX and temporary DNS failures. Enforce exact approved recipients and reject nonpublic destinations. Track retries, bounces and ambiguous handoffs durably. |
| Hosting | [Local shared routing](../hosting/network.py) and [test billing](../hosting/ledger.py) are optional simulations. | Use the direct route in both directions. No shared fallback MX or SMTP submission relay. Keep abuse controls, rate limits and an immediate stop independent of billing. |

Before using real addresses, replay the cases in isolation. Make sure a disabled alias fails at RCPT, revocation during DATA prevents deposit, and the final successful reply comes only after durable acceptance. A 4xx should be retried with limits, a 5xx should produce a visible failure, and a lost final reply should surface as uncertain. Verify that rebooting cannot replay an approved send automatically.

## 3. Publish a fresh mail identity only when ready

Use a domain such as `pilot.bots.example` and a mailbox such as `scout@pilot.bots.example`. These are reserved examples. Replace the domain, address and DKIM value and match the selector to the actual signer. A real 2048-bit public key may need multiple quoted TXT chunks.

```dns
pilot.bots.example.                 300 IN MX   10 mx.pilot.bots.example.
mx.pilot.bots.example.              300 IN AAAA 2001:db8:21::42
pilot.bots.example.                 300 IN TXT  "v=spf1 ip6:2001:db8:21::42 -all"
s1._domainkey.pilot.bots.example.   300 IN TXT  "v=DKIM1; k=rsa; p=<PUBLIC_KEY>"
_dmarc.pilot.bots.example.          300 IN TXT  "v=DMARC1; p=none; adkim=s; aspf=s"
```

Have the address provider set the IP's PTR to `mx.pilot.bots.example.` and confirm forward resolution returns the same IPv6 address. Use that name in EHLO and on the TLS certificate. Recheck the published records externally. This pilot uses a single AAAA-only MX and no A record on that host. Incoming mail from IPv4-only servers can fail.

The selected Microsoft 365 domain advertised IPv6. The consumer Outlook.com MX was IPv4-only in the [recorded snapshot](diagnostics/mx-2026-12-18.json). If a required destination has no usable IPv6 route, record the gap. A later experiment can use a stable outbound IPv4 address through network address translation while keeping SMTP on the planet. That does not solve inbound IPv4.

## 4. Run four controlled threads

Use a fresh, non-sensitive correlation label for each thread. Each row is a new message and one reply. Approve only the exact reviewed bot message. Keep raw message headers and inbox names private.

| Label | New message | Reply | Result |
| --- | --- | --- | --- |
| G1 | Planet → Gmail | Gmail → planet | Pending |
| G2 | Gmail → planet | Planet → Gmail | Pending |
| M1 | Planet → Microsoft 365 | Microsoft 365 → planet | Pending |
| M2 | Microsoft 365 → planet | Planet → Microsoft 365 | Pending |

For each leg record UTC time, address family, direction, peer MX, STARTTLS result and SMTP response. For incoming mail confirm one stored copy in the correct bot inbox, no cross-mailbox exposure, thread association, and no automatic actions. For outgoing mail inspect the recipient's original headers for the actual source IP and aligned SPF, DKIM and DMARC results. Check inbox, junk, quarantine and delayed bounces. A remote `250` only confirms that the next server took responsibility.

**Pass condition.** All eight message legs are accounted for, both providers can initiate, all bot messages required approval, the expected IPv6 peers are visible, and no shared SMTP service handled the planet's side. Report junk placement separately. Reboot once and confirm the same messages and receipts with no duplicate sends.

## 5. Shut down or roll back

Stop new sends first. Disable bot approvals, reconcile any in-flight receipts and preserve accepted mail. Keep the dedicated endpoint under control while DNS caches and sender retries drain. Withdraw only pilot records and routes, revoke pilot keys when safe, restore the earlier runtime and kernel together from the agreed recovery point, and verify ordinary ship health. Never reset the planet as a shortcut.

## Reference material

- [SMTP routing and delivery responsibility](https://www.rfc-editor.org/rfc/rfc5321.html#section-5), [STARTTLS state reset](https://www.rfc-editor.org/rfc/rfc3207.html#section-4.2) and [IPv4/IPv6 interoperability](https://www.rfc-editor.org/rfc/rfc3974.html#section-3)
- [Google sender requirements](https://support.google.com/mail/answer/81126?hl=en), [Exchange Online IPv6 behavior](https://techcommunity.microsoft.com/blog/Exchange/ipv6-updates-for-exchange-online/4283063) and [DMARC alignment](https://www.rfc-editor.org/rfc/rfc9989.html#section-3.2.10)
- [Earlier Tlon hosting and self-hosting design](history/Direct-Bot-Mail.md) and [local verification record](../VERIFICATION.md)
