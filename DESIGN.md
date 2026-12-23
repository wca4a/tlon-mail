# What belongs to the planet

A human and each bot can have a separate address on one planet. The planet is the authority for whether the mailbox exists, whether it accepts a message, and what the owner has already reviewed. A transport provider can make the planet reachable or sell a send. The data model has no dependency on a provider account.

## The running implementation

| Piece | Responsibility |
| --- | --- |
| `protocol/mail/app/mail.hoon` | The `%mail` Gall agent stores permissions, inbound messages, drafts, flags, request identities and delivery results. It validates mailbox generations, revisions and exact approved contents. |
| `protocol/arvo/sys/vane/smtp.hoon` | The `%smtp` vane runs the inbound and outbound SMTP state machines, validates recipient policy via Gall, deposits mail, and reports delivery results. |
| `protocol/vere/smtp.c` | The native driver owns sockets, TLS, certificate checks, line buffers and signing. The hosted transport consumes a separate one-use permit. The direct path runs without a permit. |
| `protocol/planets.py` and `protocol/mail-local.hoon` | The test harness stages a fresh fake-ship kernel. It uses a fixed local Khan action and snapshot route over each pier's Unix socket. |
| `protocol/files.py` and `protocol/archive.py` | Canonical multipart encoding, file descriptions, hash-checked storage and owner migration. |
| `office.py` and `server.py` | A local controller translates browser and bot requests into limited actions. It serves a single operator with access to both test ships. The standalone branch skips loading `hosting/`. |
| `hosting/` | Optional shared submission, IPv4 fallback or forwarding, and an owner-wide test ledger. The SQLite tables contain account references, tiers, credit requests, item identifiers, timestamps, routes, digests and outcomes. They contain no message bodies or address books. |
| `web/` and `client/` | Full responsive browser client, offline simulation and opt-in Tlon React Native screen. The native screen uses the same owner API. |

## A message crossing the boundary

1. The sender connects to the local MX endpoint. The two-planet outbound client requests STARTTLS and verifies the configured peer. Direct inbound SMTP advertises STARTTLS. The lab's shared listeners require it.
2. `RCPT TO` checks the envelope recipient against the current `%mail` mailbox generation. A disabled or unknown address returns `550`. The visible `To` header cannot reroute a message.
3. Gall checks the same generation again at deposit time. The SMTP success response follows the Gall acknowledgement. Inbound messages consume no stamp. A received message has no authority to initiate actions.
4. A scoped bot token may read incoming mail and its own proposals for one enabled bot. In review mode it can create a new draft. It cannot use the owner operations, see personal or sibling inboxes, edit an owner's text, manage tokens or spend stamps. Grants live in the controller's memory for the current session. Anyone with control of the whole pier or host is outside this protection.
5. The owner reviews one recipient, subject, body, parent message, ordered file list with hashes, sender, current revision, price and route. Gall checks the approved content and policy generation. A stale approval cannot send a changed draft. An exact repeat returns HTTP 409 with the existing receipt. A changed draft under an existing request ID is a conflict.
6. On a hosted route the controller reserves a stamp and publishes a short-lived, single-use local permit bound to the envelope and exact pre-encoding message. The native driver checks that permit. The shared relay also checks the test signature against a pinned public key and atomically claims the reservation before forwarding.
7. The outbound native driver signs the final wire form. An accepted, rejected or ambiguous handoff becomes a receipt on the sender. The optional ledger converts that result into a debit, release or hold. The controller reconciles known outcomes on snapshots, before new hosted sends and on restart. A local wait timeout leaves live attempts active.

## Queue and recovery

Gall keeps a FIFO with one active transfer and up to 32 waiting approvals per planet. The outbound socket uses ID 0. After the final response the vane retains the verdict through QUIT. Vere unlinks the socket before reporting its closure. Only then does Gall receive the verdict and dispatch the next eligible job. Each job keeps its original sender, file manifest, permission generation and revision. A policy change cancels waiting jobs for that mailbox at dispatch. Restart cancels waiting jobs so a move cannot silently switch their route. An interrupted transfer before DATA fails. A disconnect during the final handoff leaves the result uncertain unless a complete reply is already recorded.

Every outgoing ID includes a fresh random suffix. Each hosted permit file names that ID, so waiting jobs cannot overwrite one another or collide with an earlier pier’s first draft. A permit expires after 120 seconds. On pause, unused queued permits are withdrawn. A missing or expired permit fails closed. A review draft with an interrupted reservation releases its hold on recovery. Uncertain transfers stay held.

## Files on the pier

The controller freezes a deterministic multipart body from the reviewed text and uploaded bytes. It writes the object under its SHA-256 digest in `p/.urb/mail` before saving the draft. Gall stores the matching manifest and object digest. An owner edit produces a new revision. Before sending, the controller checks every file, reconstructs the body and compares it with the saved object. The hosted permit also covers the object digest. Vere reads the bounded object by hash, checks the digest, signs the complete MIME message and feeds it to TLS in blocks. A fixed boundary is safe here because all generated parts use base64.

On receipt, Gall commits the entire original message before the final SMTP 250. The controller can subsequently copy the wire into the same private object store. It syncs and verifies the object before asking Gall to replace the live copy with the digest. Historical events may still contain the original wire. Mailbox scries return 32 metadata rows at a time. A separate scry reads one unpacked message. A download resolves the selected message and part index under owner authorization. A hash alone cannot retrieve a file.

## Connectivity choices

A local address such as `scout@sampel-palnet.bots.test` is independent of the route. The domain identifies the recipient planet. The local part selects an enabled mailbox. A production MX record would name a mail host whose A and AAAA records supply transport addresses. This fixture pins names to loopback endpoints and allocates unprivileged ports. There is no public DNS.

| Route | Inbound | Outbound | Who sees plaintext during transport |
| --- | --- | --- | --- |
| Shared hosting | Native IPv6 on `::1`. IPv4 fallback on `127.0.0.1` terminates TLS, checks the actual recipient on the planet, and forwards over a second TLS session. | The shared relay verifies the exact reserved message and forwards it. | Endpoints, the shared fallback on IPv4, and the outbound relay for mail they handle. |
| Dedicated upgrade | A local IPv4 TCP forwarder passes the stream to the same planet. The TLS connection terminates on that planet. | The hosted driver connects directly to the other test MX after the same permit and quota checks. | Mail endpoints. The forwarding proxy can still observe traffic metadata. |
| Independent | Both planets listen on IPv6 loopback by default. | Direct IPv6 loopback without the hosting package. The IPv4 peer fixture tests the other address family. | Mail endpoints. |

All components run under one local user for testing. This is a routing demonstration, with no real leased IPv4 address, source-IP reputation isolation, physical separation or privacy guarantee against the host administrator. The fixture intentionally allows the operator to choose either service mode. Production hosting would require trusted network egress enforcement outside tenant control.

## Test protocol and portability

- `%mail` accepts locally scoped actions for policies, drafts, edits, flags and final submission. `%smtp` receives a `%post` from the local mail agent and reports a `%receipt`. The fixed peer domains and permitted ships are test fixtures.
- A message has one recipient. Outgoing mail uses a plain-text UTF-8 body of up to 1,600 bytes and a subject of up to 220 bytes. A message can carry up to eight files totaling 1 MiB. The receiving vane accepts at most 2 MiB and 32,768 lines, with up to 998 bytes of content per line. The browser renders text and never executes inbound HTML. This is a narrow SMTP and MIME implementation.
- Exports include the original received wire message, authored content, flags and mailbox policies. They exclude wallet, keys and grants. A stopped pier retains the working state, including deduplication and in-flight metadata. Moving the test piers without key files provisions fresh local test keys. Moving real mail would require continued control of the domain and a signing-key transition.
- The HTTP token adapter and the billing fixture are separable. The free mode still uses the local controller for the UI. The Gall state is version 4. Archive version 2 includes the file objects. The owner importer accepts both v1 and v2 lab exports and assigns new local message IDs. It never restores active approvals, bot access or billing state.

## Before public mail

A deployment would need public domain ownership, DNS and reverse DNS, real port 25 ingress and egress, a production transport with interoperable SMTP and MIME, certificate and signing key rotation, SPF, DKIM and DMARC, delivery backoff, bounce processing and operator recovery, storage quotas and retention, and an operational abuse process. Inbound spam and malicious attachments would need handling even for free inboxes. Price alone cannot protect a shared sender reputation.

Hosted submission also needs account-bound authorization, externally enforced egress policy, isolated tenants, payment reconciliation, complaint handling, suspension and audited support tools. The native app would need authenticated ship access and device testing. The lab contains no payment processor, public endpoints or deployed production changes.
