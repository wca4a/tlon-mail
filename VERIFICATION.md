# Local verification · v0.2.0-lab.1

Tested on an Apple silicon Mac on December 23, 2026. The lab used fresh fake Urbit planets, the native Vere SMTP driver, the Arvo vane, the Gall agent, generated test keys and loopback sockets. No public email, hosted planet, DNS change, real postage or production account was involved.

## What passed

| Check | Observed result |
| --- | --- |
| Offline tests | 17 cases covered file limits and hashes, inert HTML, test postage, concurrency, interrupted reservations and the network diagnostics. |
| Native transport | 12 checks covered bot scope, owner approval, refusal of invalid permits, more than one page of mail, independent signature verification, optional hosted routes, restart and a stopped-pier move. |
| Packaged launchers | Both startup modes worked. The independent copy could send after the hosting package was physically removed. The hosted ledger stayed unchanged. |
| Scripted MX | The real native sender bound its source and delivered over IPv6 and IPv4 loopback. A multiline greeting, extra capabilities, mixed-case STARTTLS, a fresh EHLO after TLS and a bare final code all worked. Missing STARTTLS, inconsistent or excessive replies, 451 and 550 produced distinct receipts. |
| Overlapping approvals | Two bot messages delivered in order. Changing the second mailbox's permission while queued prevented a second connection. A second test delayed the shared relay, queued another job and observed exactly one debit after success and a late refusal. |
| Recovery | Dropping the final reply left delivery unconfirmed. Stopping the sender with one DATA reply pending and one job queued preserved uncertainty for the first and canceled the second. Repeating an exact approval returned the stored status in HTTP 409. No retry ran automatically. |
| Attachment delivery | A bot proposed a 12 KiB binary file with a Unicode name and an empty file. Reordering, removing, renaming or changing a digest invalidated approval. A file-only message worked. The owner downloaded each file. The bot could neither download nor send. |
| Full-size file | A 1,048,576-byte file traveled in signed multipart mail over direct IPv6. The wire was about 1.44 MB. The Gall metadata snapshot for the fixture was under 5 KiB. An independent OpenSSL check verified the lab DKIM signature. Byte comparisons passed after download, restart and reimport. |
| Inbound MIME | Two synthetic long-header messages with HTML and mixed alternatives exceeded the earlier size and line limits. Stored wire data matched the inputs. The viewer extracted text and ignored scripts, styles and remote images. |
| Archive migration | A fresh copy of the previous Mac release exported ten synthetic messages including one 8 KiB file. This build imported them once, preserved a disabled mailbox and required a new review. Corrupt v2 objects were rejected before import. |
| Browser | The live web client covered grants, file selection, confirmation, download, retry, export, import and route controls. Layout checks ran at 320, 390, 540, 800, 820, 1056, 1120 and 1440 pixels. The standalone HTML preview was tested separately with simulated data. |
| Tlon client | The isolated React Native Web view exercised attachment upload, review, download, correction after refusal and Reply on messages received before a permission change. The view, adapter and both file helpers passed strict TypeScript checks. The client patch passed forward and reverse checks against the pinned revision. |

## Reproduce the run

Run the [local and browser checks](DEVELOPMENT.md) from a fresh extraction of the Apple silicon kit. Compare the ZIP with the release's `SHA256SUMS` first. The files below identify the build tested here. Recompiling in a different directory can change the executable digest.

| Input | SHA-256 or Git revision |
| --- | --- |
| `runtime/urbit` | `019a629f34369a4a8e29ad138f1994b95473c4cd33f7bb2e4dd01ba7bd3781c9` |
| `runtime/brass.pill` | `b4babd14e9f1acbdb421b3c31c215ee637ad6691b7e382b99c6fd8991e623708` |
| Vere | `697fc95ddd5fb787e1f71d8a383a2587f1538c94` |
| Arvo and base-dev | `88c6173048d61ebd86455f0c1a8ce8f8099cbe01` |
| Tlon Apps patch target | `6ac81fb86d1a1389070ef8ded68de15582e8edb3` |

Vere uses its default 32-bit noun representation in an arm64 macOS executable. The tests did not enable `VERE64`. The sender allows eight files totaling 1 MiB and the receiver limits complete wire messages to 2 MiB and 32,768 lines.

## Still unverified

The synthetic MX and MIME fixtures are independent local tests. They provide no evidence of Gmail, Outlook.com or Microsoft 365 delivery, inbox placement or public IPv6 routing. The [hosted pilot checklist](docs/hosted-pilot.md) covers those checks. The full Tlon application, physical iOS and Android file pickers, and OS share dialogs remain untested. This development kit is restricted to loopback.
