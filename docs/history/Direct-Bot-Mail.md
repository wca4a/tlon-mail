# Direct email for hosted and self-hosted bots

**Give an address to each bot and an Internet mail endpoint to each participating planet.** Every planet can be its own mail exchanger (MX). A shared network router can deliver TCP packets by destination IP while Vere handles the SMTP connection. No central service has to accept, decrypt or store those messages.

The first version should support both Tlon-managed and owner-managed domains. Owners who want an address to survive a hosting change should be able to use their own domain from day one. Make email optional. Activating Scout should leave Quill untouched. An owner can start with receive-only access, then allow drafts with approval for each send.

## How addresses would work

| Example | Where it goes |
| --- | --- |
| `scout@sampel-palnet.bots.example` | Scout’s mailbox on the hosted planet |
| `quill@sampel-palnet.bots.example` | A separate bot on the same planet, using the same public IP |
| `scout@bots.garden.example` | A similarly named bot on an independent owner’s planet |
| `scout@bots.example` and `quill@bots.example` on **different** planets | A common domain would require someone to route by recipient |

Internet mail servers query [MX for the domain](https://www.rfc-editor.org/rfc/rfc5321.html#section-5) and connect on [TCP 25](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.5.4.2). The recipient is learned later, at [RCPT TO](https://www.rfc-editor.org/rfc/rfc5321.html#section-3.3). Ordinary HTTP host routing, different MX names sharing one IP, a private port per planet or several equal-priority MX records cannot select a planet by mailbox. STARTTLS comes [after the greeting and EHLO](https://www.rfc-editor.org/rfc/rfc3207.html#section-4), so TLS server names cannot reliably make that decision either.

For broad compatibility, budget one stable public IPv4 destination per active planet. A single server or IP router can carry many of those destination addresses. A dedicated machine per planet is unnecessary. IPv6 is worth adding, but [an IPv4-only sender cannot reach a sole IPv6 MX](https://www.rfc-editor.org/rfc/rfc3974.html#section-3). A shared IPv4 fallback would bring back an SMTP intermediary for some mail.

### Opt-in behavior

1. **Off by default.** The owner enables email on a specific bot. First activation provisions the domain and route. Later activations add a mailbox on the planet. Offer an opaque domain label to avoid coupling a public address to a personal ship name.
2. **Receive only.** The server checks the envelope recipient against the current mailbox registry. Store messages without invoking a model automatically. Reject unknown or disabled aliases before accepting the body. Use a temporary failure if the registry is unavailable.
3. **Approve sends.** The bot can draft a first message or reply. Show the exact address, recipients, subject, body and attachments to the authenticated owner. Recheck the permission version and binding before delivery. Email content never grants tools or owner authority. Consider automatic sends only as a later explicit opt-in with recipient restrictions, quotas and an emergency stop.
4. **Disable or move.** Revoke pending grants, keep already accepted mail private, and never silently reassign an address to another bot. After the last mailbox is disabled, drain pending delivery and retire the endpoint safely. A [Null MX](https://www.rfc-editor.org/rfc/rfc7505.html#section-3) can retire a dedicated inactive domain after it stops sending. Keep addresses reserved through DNS caching and sender retries. A customer-owned domain can follow the planet to another host. A Tlon-provided address could also follow a ship if Tlon offers a verified DNS handoff for self-hosters. That would retain a dependency on Tlon for naming.

Bot clients can read mail and propose sends through a scoped Gall interface. IMAP and public password-based submission are unnecessary for the bot-only version. In production bind an alias to an immutable bot ID, verified owner and planet. A rotating session or mutable display name is a poor identity. Keep the inbox, draft, tool grants, memory and reply authority separate for each bot. The lab uses local aliases as identities and a trusted local operator.

## What ran

Two isolated fake planets ran the modified Vere, `%smtp` vane and `%mail` app on one computer. Their test labels represent the hosted and self-hosted roles. Neither was a deployed service.

| Test | Observed |
| --- | --- |
| Private DNS | A local authoritative fixture answered MX, A, AAAA and DKIM TXT queries. A Python startup helper resolved the peer route and passed it into Vere. |
| SMTP | `~sampel-palnet` listened on `127.0.0.1:22027` and `~palnet-sampel` on `[::1]:22027`. Both used the same port. Each made its own outbound connection and verified its peer certificate. |
| First message | The operator approved a new message from `scout@sampel-palnet.bots.test`. The custom-domain inbox at `scout@garden.test` stored it in receive-only mode without inference. |
| Reply | After enabling review, a real tool-free Harness session used a local model fixture. The operator approved the exact reply. The other planet received one threaded message. Both directions used TLS 1.3. |
| Mail authentication | Each Vere process signed its own mail using an independent 2048-bit RSA key outside the pier. A separate DKIM implementation checked the stored bytes against test DNS. Changed body, changed From and the wrong key all failed verification. |
| Revocation and recovery | Changing policy between RCPT and DATA caused a 451 with no deposit. Revocation blocked a stale approval even after reactivation. Both planets kept messages, permissions and receipts across restart with no new outbound SMTP handshake. |

I also ran a standalone test using the public Urbit source inputs, local Khan commands and two new fake planets. It sent two independently approved, signed messages in opposite directions, verified both signatures, then disabled both addresses. This path needs no Harness checkout, Tlon account or external model.

The test uses explicitly allowed loopback routes, two fixed domains, one recipient per transaction and small plain-text messages. The controller supplies routes at startup. No real public DNS was changed, no email went to an Internet recipient and no hosted fleet configuration was changed. Successful tests do not establish Internet delivery, spam-folder placement, live cluster capabilities or throughput.

## Routing mail to a hosted planet

```text
Internet sender  →  planet’s public IP on TCP 25  →  private TCP port on its Vere
                                                               ↓
                                                    %smtp → %mail → bot
                                                               ↓
Recipient MX     ←  planet’s outbound source IP   ←  approved, signed message
```

Give each participating planet a stable mail IP. Route incoming TCP 25 by destination address to an unprivileged port on that planet. Preserve the remote sender’s IP for filtering. When the planet moves, update its private endpoint while keeping the public address stable.

On Kubernetes, [Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/) handles HTTP and HTTPS. A [TCP Service](https://kubernetes.io/docs/concepts/services-networking/service/) can expose the SMTP listener if the network routes the allocated IP to it. Configure outbound routing separately so the planet sends from that same IP. Verify both directions after rescheduling.

| Component | Change to ship |
| --- | --- |
| Owner controls | Owner-verified activation, domain verification, DNS ownership, endpoint lease, revocation, migration and billing. Show pending, ready, suspended and disabled states. |
| Hosting platform | Opt-in listener and key references, private backend port, certificate renewal, readiness probes, controlled stop and startup. Do not run the public listener as root. |
| Network | Route the leased TCP 25 address to one ship. Select that same address for its Internet SMTP egress, preserve incoming source identities and prevent cross-tenant address use. Keep SMTP and TLS termination on the planet. |
| Vere and Arvo | Harden the device and vane, support normal SMTP peers, general DNS and recipient selection, receive limits, delivery retries, signing, upgrades and recovery. |
| Gall and Harness | Persist inbox and outbox state, authorize per bot and per action, handle abuse and failure notices, and enforce permission changes before each attempt. |

**Sleep is a product decision.** Keep pilot planets online. If a planet is down, the remote sender owns undelivered mail and [can queue and retry](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.5.4.1). Prolonged downtime can mean delays or bounces. Later, test a rate-limited wake on a connection to its allocated IP. Avoid waking sleeping planets indefinitely on arbitrary traffic. Do not acknowledge mail while it exists only in volatile memory. A recipient cannot recover accepted mail by relying on the sender to retry.

This design still needs a live test of routing, port policy and reverse DNS on an approved host.

## Self-hosting with an owner’s domain

Use the same transport and mailbox with a local configuration instead of the hosted provisioning API. Keep the domain, signing identity, sender permissions and exportable mailbox under owner control. The intended standalone DNS and SMTP setup would work without a Tlon account. The bot demonstration uses Tlon’s Harness, which is an additional dependency for that part of the lab.

| Owner’s situation | Direct path |
| --- | --- |
| Planet already on a mail-capable VPS | Reuse its stable public IP if port 25 is free, the provider permits direct mail and the owner can set reverse DNS. Extra address cost may be zero. |
| Home planet with its own suitable public IP | Route TCP 25 to the planet’s private listener. Confirm outbound TCP 25, stable egress, working PTR, provider permission, uptime and IP reputation. |
| Home connection behind carrier-grade NAT or blocked inbound delivery | Ask for an eligible public IP or use an owner-operated mail-capable VPS. Where permitted, a private network tunnel can carry packets in both directions, with the VPS acting only as the IP router. Preserve the original source and use that VPS address for SMTP egress. |
| Only outbound delivery is blocked | Keep direct inbound SMTP. Move egress to an approved mail-capable network, or opt into outbound-only submission through a relay. A relay changes the outbound trust model. |
| Owner already uses Google Workspace or another provider for the root domain | Choose a dedicated subdomain such as `bots.garden.example`. Replacing the root MX could divert all of the owner’s normal email. |

A static residential address can still be excluded from direct SMTP by [provider policy](https://www.spamhaus.org/blocklists/policy-blocklist/). Verify the provider’s terms. Public mail exchange uses port 25. Ports 587 and 465 are for [submission](https://www.rfc-editor.org/rfc/rfc6409.html#section-3.1) to a service accepting that role.

### Example for a new dedicated domain

```dns
bots.garden.example.                 300 IN MX  10 mx.bots.garden.example.
mx.bots.garden.example.              300 IN A   192.0.2.42
bots.garden.example.                 300 IN TXT "v=spf1 ip4:192.0.2.42 -all"
s1._domainkey.bots.garden.example.   300 IN TXT "v=DKIM1; k=rsa; p=<PUBLIC_KEY>"
_dmarc.bots.garden.example.          300 IN TXT "v=DMARC1; p=none; adkim=s; aspf=s"
```

The IP and key are placeholders. Publish the DKIM **public** key only. Set the [reverse PTR through the address provider](https://docs.us.ovhcloud.com/en/network/dns/configure-reverse-dns) to `mx.bots.garden.example.` and make that name resolve back to the address. Use the same host name in the greeting and a certificate valid for the MX host. Keep signing keys, DNS credentials and private TLS keys out of Gall state, bot tools, logs and backups of the pier. Provide separate secure key recovery or rotate on migration.

Start with DMARC monitoring, inspect authentication results, then enforce a policy on the dedicated sending domains. [Strict alignment](https://www.rfc-editor.org/rfc/rfc9989.html#section-3.2.10.2) matters when multiple parties can sign for sibling subdomains. Configure DNS explicitly, verify the exact sender and envelope identity before signing, and isolate bot mail from the company’s primary domain.

## Cost and deliverability

[OVHcloud US](https://us.ovhcloud.com/network/additional-ip/) lists additional IPv4 addresses at **$2.40 each per month**. This illustration assumes one billable IPv4 per active planet. Availability, address-block size, provider limits, standby addresses and contract terms could change the result.

| Active planets | Bot addresses at three each | IPv4 per month | IPv4 per year |
| ---: | ---: | ---: | ---: |
| 1 | 3 | $2.40 | $28.80 |
| 100 | 300 | $240 | $2,880 |
| 1,000 | 3,000 | $2,400 | $28,800 |
| 10,000 | 30,000 | $24,000 | $288,000 |

A fourth mailbox on a planet needs no additional IP. Add storage, network, always-on compute, monitoring, support and abuse response separately. If scale warrants it, compare address rentals or ownership with [OVHcloud BYOIP](https://us.ovhcloud.com/network/byoip/), which accepts eligible IPv4 prefixes from /24 to /19. Acquiring the addresses is a separate cost. Check reputation before committing.

[OVHcloud](https://docs.us.ovhcloud.com/en/bare-metal-cloud/dedicated-servers/mail-sending-optimization) documents that public cloud instances generally block outbound port 25 by default while dedicated servers generally permit it subject to anti-spam controls. [Google Cloud](https://docs.cloud.google.com/compute/docs/tutorials/sending-mail?hl=en) normally blocks external destination port 25 with project-specific exceptions. Verify actual support in each placement before offering direct mail there.

An IP per planet does not isolate the primary domain’s reputation. [Gmail combines subdomains for bulk-sender classification](https://support.google.com/a/answer/14229414?hl=en). At 1,000 planets, five messages each to personal Gmail accounts in a day puts the domain around the 5,000-message threshold. Start with [SPF, DKIM, DMARC, TLS and valid forward/reverse DNS](https://support.google.com/a/answer/81126?hl=en), low quotas, per-bot and fleet controls, complaint monitoring, bounce suppression and operator suspension. Passing authentication never guarantees inbox placement.

## From demo to the first Internet pilot

Start with one always-on test planet and two bots, plus an independent owner-operated VPS on an unused domain. **The first gate is network eligibility.** Confirm stable IPv4 allocation, permission for TCP 25 both ways, egress identity, reverse DNS and the ability to move the IP. Do this before investing in fleet automation.

| Workstream | What remains before expansion |
| --- | --- |
| Runtime | Replace fake-ship restrictions with an opt-in production build after review. Use maintained TLS, automated certificate rotation, safe key management, standard SMTP multiline replies and extensions, multiple recipients, MIME, UTF-8 handling and tested size limits. The [test runtime pins an obsolete OpenSSL version](https://github.com/urbit/vere/blob/697fc95ddd5fb787e1f71d8a383a2587f1538c94/ext/openssl/build.zig.zon). |
| Delivery | Resolve arbitrary eligible recipient MX records at send time. Support priority, fallback, DNS errors and Null MX. Restrict egress to legitimate mail destinations. Build a durable outbox with temporary deferrals, retries, failure reports, bounce handling, and reconciliation after ambiguous disconnects. Distinguish remote acceptance from inbox delivery. |
| Inbound | Reject abusive traffic before plaintext reaches the persistent Urbit log. Check sender authentication, preserve original envelope data, keep large attachments outside the event log, and define retention and deletion. A successful final response transfers [delivery responsibility](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.2.5). Provide a [postmaster mailbox](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.5.1) and a monitored abuse address. |
| Owner safety | Authenticate the actual owner, bind the immutable bot identity, display the precise outgoing content and enforce revocation. Determine replies from validated message headers and owner review, never blindly from a bounce address. Treat incoming mail as untrusted. Avoid [automated reply loops](https://www.rfc-editor.org/rfc/rfc3834.html#section-2). |

**Exit test.** After authorization, use controlled Gmail, Outlook and custom-domain inboxes. Verify bidirectional first messages and replies, inspect received headers for aligned SPF, DKIM and DMARC, record inbox versus spam placement, and test outages, disk limits, ambiguous acknowledgments, revocation, and a controlled migration with no misdelivery. Suspend outbound delivery first on abuse. Keep accepted messages and route ownership intact through rollback. These public checks are pending.
