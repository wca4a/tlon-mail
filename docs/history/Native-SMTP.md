# SMTP on an Urbit planet

**Yes.** I tested an Arvo vane called `%smtp` on a disposable `~sampel-palnet`. A standard Python SMTP client delivered two messages over TCP and STARTTLS directly to Vere. After simulated owner approval, the planet opened a second encrypted SMTP connection back to its own listener and delivered Scout’s reply to Quill. There was no external mail daemon or SMTP service in the path.

This is a local test of two aliases on one planet. A real Harness ran the bot sessions. A local fixture supplied model answers and the test script acted as the owner. No mail went to a public recipient.

## The division of work

| Layer | Code in the lab | What it owns |
| --- | --- | --- |
| Vere | `pkg/vere/io/smtp.c` | TCP listen, accept, connect, backpressure, framing, timeouts, TLS, certificate verification and disconnects. The new driver uses the existing libuv and OpenSSL dependencies. |
| Arvo | `sys/vane/smtp.hoon` | SMTP client and server state, greeting, STARTTLS negotiation, envelope, recipients, data termination, dot handling, delivery and replies. |
| Gall | `%mail` | Mailboxes, original message bytes after SMTP transparency removal, draft, exact approval, sending permission and receipt. |
| Harness | Separate bindings | Each session sees the message selected by the mailbox and can propose a reply. The test sessions have no tools. |

The [stock driver registry](https://github.com/urbit/vere/blob/697fc95ddd5fb787e1f71d8a383a2587f1538c94/pkg/vere/auto.c#L478-L500) has no public SMTP listener. [Lick](https://docs.urbit.org/urbit-os/kernel/lick) supports local IPC. A vane acting alone cannot open a TCP socket. The patch adds 492 lines of C in `io/smtp.c`. It registers `u3_smtp_io_init` in `auto.c`, declares it in `vere.h` and includes the file in `build.zig`. A separate optional test patch disables mDNS and limits ordinary outbound HTTP to numeric loopback on the fake ship.

[Arvo discovers vane files](https://github.com/urbit/urbit/blob/88c6173048d61ebd86455f0c1a8ce8f8099cbe01/pkg/arvo/sys/arvo.hoon#L953-L980) and [accepts full vane names](https://github.com/urbit/urbit/blob/88c6173048d61ebd86455f0c1a8ce8f8099cbe01/pkg/arvo/sys/arvo.hoon#L1801-L1814). The test used the existing [`%meta` request form](https://github.com/urbit/urbit/blob/88c6173048d61ebd86455f0c1a8ce8f8099cbe01/pkg/arvo/sys/lull.hoon#L4735-L4752) for Gall submission and a [local Gall poke](https://github.com/urbit/urbit/blob/88c6173048d61ebd86455f0c1a8ce8f8099cbe01/pkg/arvo/sys/vane/khan.hoon#L104-L113) for delivery and receipts. Neither `arvo.hoon` nor `lull.hoon` needed edits. The new vane is 321 lines of Hoon. A supported kernel API should define versioned SMTP requests and responses in `lull.hoon`, with caller permissions, state migration and an upgrade plan.

The device signals startup, connection, completed TLS handshake, command, batch of body lines and disconnect. The vane returns a listen request, dial request, bytes to write, a TLS upgrade or permission to read more. These small, deterministic messages keep wall-clock timeouts, keys and socket handles outside the kernel. On restart the vane drops stale connections and keeps the delivery counter. Only the local `%mail` route can ask it to send in this lab.

## When is a message accepted?

```text
Sender      TCP + STARTTLS      Vere      line events      %smtp
  │                              │                           │
  │  RCPT TO:<scout@planet.test> ├──────────────────────────►│
  │  DATA and message body       ├──────────────────────────►│
  │                              │                           ├──► %mail
  │                              │                           │    store envelope + body
  │                              │                           ◄─── Gall acknowledgment
  │                              │◄──── release effect ──────┤
  │◄──── 250 Stored on planet ───┤      after log commit     │
```

The [final 250 after DATA transfers responsibility](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.2.5). The vane waits for Gall’s positive acknowledgment. In the tested runtime’s normal persistence mode, [disk completion advances the committed event number](https://github.com/urbit/vere/blob/697fc95ddd5fb787e1f71d8a383a2587f1538c94/pkg/vere/disk.c#L51-L57) and [Mars holds event effects until that point](https://github.com/urbit/vere/blob/697fc95ddd5fb787e1f71d8a383a2587f1538c94/pkg/vere/mars.c#L875-L895). The bot can draft later. The sender never waits on an inference request.

| Observed test | Result |
| --- | --- |
| Unknown local address or attempted relay | 550 at RCPT |
| Missing mailbox or negative Gall acknowledgment | 451 after DATA |
| Too much data | 552 after draining to the terminator. The connection still accepted NOOP. |
| Same Message-ID and visible To, different envelopes | One message in each correct inbox. Raw text and leading dots survived. |
| Python client to planet | TLS 1.2 in the recorded run. A fresh EHLO was required after [STARTTLS](https://www.rfc-editor.org/rfc/rfc3207.html#section-4.2). |
| Planet client to planet listener | TLS 1.3 in the recorded run. One approved reply delivered, one draft left in review. Both survived a restart. |

A lost final reply can cause a retry even after storage. The test verifies replay protection for the same approved dispatch. It makes no exactly-once guarantee for repeated SMTP transactions. A sender-controlled Message-ID is insufficient as a unique delivery key.

## Why batching matters

An early version committed each body line separately. The final driver groups complete lines already in memory, up to **64 lines or 4 KiB**, and stops at the SMTP dot terminator. It never waits to fill a batch. The vane decides whether to store the message.

| Body lines | One line per event | Bounded batches | Speedup |
| --- | ---: | ---: | ---: |
| 16 | 111.0 ms | 24.9 ms | 4.5× |
| 192 | 956.5 ms | 29.0 ms | 32.9× |

These are **local median times from writing the message to receiving the final 250** on an established TLS connection. Both messages were 12,363 bytes. The same binary ran on four copies of the same stopped ship, in one-line, batched, batched, one-line order. Each cell pools 14 timed samples after warm-up. The timings exclude DNS, connection setup, model work and Internet latency.

## What I would ship

**Self-hosted planet.** Give its mail host a reachable TCP port 25 and publish the right MX and address records. Forwarding that address to an unprivileged Vere port is fine. The same listener can serve every bot on the planet. A sender can queue and retry while the ship is offline. See [SMTP server availability](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.5.4.2) and [MX routing](https://www.rfc-editor.org/rfc/rfc5321.html#section-5).

**Hosted Tlonbots.** Run a shared SMTP server for a bot domain. It can route by authorized envelope recipient, queue mail during downtime and handle abuse before it reaches a ship. A single public IP and port cannot select a planet from the first TCP packet. SMTP learns recipients after the greeting, and [one transaction can name several](https://www.rfc-editor.org/rfc/rfc5321.html#section-3.3). Separate reachable addresses, including routed IPv6 addresses where available, allow direct per-planet service. The bot mailbox and permissions can live on the planet in either model.

## What still blocks Internet use

* **Privacy and resource use.** After TLS termination, even a rejected message can enter the event log. Filter obvious abuse ahead of the log, set per-sender and per-ship limits, decide retention for messages and backups, and separate large attachments from kernel state.
* **Delivery.** The client can dial only the same listener. Add MX selection, a durable outbox with retry and bounce handling, per-recipient outcomes, MIME and attachment processing, and recovery after an ambiguous send. A real reply address must be validated separately from the SMTP bounce address.
* **Operations.** Replace the lab certificate, automate renewal, deploy a supported TLS library and enforce independent owner permissions. The tested [Vere dependency](https://github.com/urbit/vere/blob/697fc95ddd5fb787e1f71d8a383a2587f1538c94/ext/openssl/build.zig.zon#L14-L17) uses [OpenSSL 1.1.1w, the last public 1.1.1 release](https://mta.openssl.org/pipermail/openssl-announce/2023-September/000274.html). For outbound mail, plan for forward and reverse DNS, SPF, DKIM, DMARC and reputation. [Google’s sender guidelines](https://support.google.com/a/answer/81126?hl=en) give concrete requirements.

Keep transport in `%smtp` and bot behavior in `%mail`. The mailbox can then upgrade independently of the kernel, and a shared Tlon service can use the same mailbox model as a self-hosted planet.
