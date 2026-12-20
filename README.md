# Tlon Mail

**One mail server per Urbit planet, one optional address per bot.** The planet runs both the SMTP server and client. Its owner decides which bots can receive mail or draft replies and approves each send. In direct mode, two planets exchange mail without a shared mail exchanger (MX) or outbound relay.

**Local prototype.** The lab runs two disposable fake ships on one Mac. They exchange real SMTP traffic over loopback using fixed `.test` domains. Public Internet delivery is still untested.

[Download the Apple silicon lab](https://github.com/wca4a/tlon-mail/releases/download/v0.1.0-lab.1/Tlon-Mail-Mac.zip) · [Hosted pilot checklist](docs/hosted-pilot.md) · [IPv6 planner](docs/IPv6-Mail-Planner.html) · [Local test results](VERIFICATION.md)

## Design

In the lab, two bots named Scout and Quill share a single SMTP listener. In `scout@sampel-palnet.bots.test`, the domain identifies the planet and `scout` selects the mailbox. The owner can disable Scout without interrupting Quill.

| Layer | What it does |
| --- | --- |
| [Vere runtime · C driver](protocol/vere/smtp.c) | Opens and accepts TCP connections, handles TLS, checks peer certificates and signs outgoing mail with DKIM. |
| [Arvo kernel · `%smtp` vane](protocol/arvo/sys/vane/smtp.hoon) | Runs the SMTP conversation in Hoon. It interprets commands and replies, requests STARTTLS and asks the mailbox whether to accept a recipient. |
| [Gall application · `%mail` agent](protocol/mail/app/mail.hoon) | Stores addresses, permissions, messages, drafts and delivery receipts on the planet. |

### Direct SMTP without a shared MX

The sender's mail server connects directly to Scout's planet. To send a reply, the planet connects to the recipient's own MX. The [self-hosted lab](Start-Self-Hosted.command) uses fixed loopback addresses. A public deployment would point the mail domain's MX record at the planet's own SMTP host.

Follow the **solid arrows** down for incoming mail and up for the approved reply. The dashed arrows carry acknowledgments and delivery results.

```mermaid
flowchart TB
    accTitle: Direct SMTP without a shared MX
    accDescr: Mail enters through Vere and Arvo. Gall stores it before the final 250 returns to the sender. The owner-approved reply goes from Gall through Arvo and Vere to the recipient's MX. The result returns to Gall.

    subgraph outbound["Outbound · Scout's reply"]
        direction BT
        G2("Gall · %mail agent<br/>Check approved draft") --> A2("Arvo · %smtp vane<br/>Run SMTP client")
        A2 --> V2("Vere · runtime<br/>TLS and DKIM signing")
        V2 --> MX["Recipient's MX"]
        MX -. SMTP reply .-> V2
        V2 -. Status .-> A2
        A2 -. Receipt .-> G2
    end

    subgraph inbound["Inbound · Mail for Scout"]
        direction TB
        Sender["Sender's mail server"] --> V1("Vere · runtime<br/>Accept SMTP over TLS")
        V1 --> A1("Arvo · %smtp vane<br/>Check recipient")
        A1 --> G1("Gall · %mail agent<br/>Store if still enabled")
        G1 -. Stored .-> A1
        A1 -. Accept .-> V1
        V1 -. Final 250 .-> Sender
    end

    classDef peer fill:#FADE7A,stroke:#CEB454,color:#1A1818
    class Sender,MX peer
    linkStyle 0,1,2,6,7,8 stroke-width:2.5px
```

**Receiving.** At `RCPT TO`, `%smtp` checks that Scout's address is enabled. After the message arrives, `%mail` checks that the permission is still current and stores the message. Only then does `%smtp` return the final `250 Stored on planet`.

**Sending.** Scout can propose a reply. Only the owner can approve the exact draft in the [web client](web/mail.js). `%mail` checks the draft and permissions again, then asks `%smtp` to deliver it. Vere signs and transmits the message. The vane reports the result back to `%mail`.

The planet keeps its mail and permissions when the owner switches [between hosted and self-hosted routes](DESIGN.md#connectivity-choices). The optional hosting service handles routing and simulated postage.

**Why a custom build?** The Gall app needs the Arvo vane to speak SMTP and the Vere driver to reach the network. The [build script](protocol/prepare.sh) applies the [Vere patches](protocol/vere/) and adds the vane to a copy of Arvo. See the [build instructions](DEVELOPMENT.md#build-the-native-runtime).

## Where we left off · December 18, 2026

We verified STARTTLS, DKIM signatures, mailbox isolation, approval and revocation, and persistence across restarts. The independent mode also worked with the hosting package removed. The hosting plans and postage are simulations.

- **Hosted planet** — The pilot still needs a disposable planet, a routed mail IP and an unused test domain. No hosted runtime or DNS was changed.
- **Gmail and Microsoft 365** — All five Gmail MX hosts and the specific Microsoft 365 tenant we want to test advertised IPv6. The consumer Outlook.com, Hotmail and Live MX hosts returned only IPv4 in the same day's checks. DNS alone cannot establish delivery in either direction. [Network results](docs/diagnostics/README.md)
- **Mac** — The Mac had private IPv4 and no default IPv6 route. Direct TCP 25 connections to the two selected providers timed out before a greeting. The lab uses high loopback ports. No Internet email was submitted.

## Next session · December 19, 2026

**First, prove the host can exchange SMTP traffic.** The target is one real planet receiving and sending directly over IPv6, with no shared MX, SMTP proxy or outbound mail relay. Multiple bot addresses can share the planet's domain and IP.

> **Request for hosting**
>
> Can we reserve one disposable, always-on planet with a stable, globally routed IPv6 address, inbound and outbound TCP 25, control of reverse DNS, and an unused mail subdomain? We need access to deploy and roll back a test build of Vere and its matching Arvo kernel on that planet. Please keep existing mail domains and production ships unchanged.

1. **Check the route.** Confirm the planet's address survives a restart. Test port 25 from outside and to both recipient MX hosts from the actual hosting network. Confirm which source IP the recipients will see.
2. **Build a pilot runtime.** The checked-in driver accepts fake ships on loopback only. The vane and local controller pin two test domains. A stock ship cannot run this by installing a Gall desk alone. Run the Mac build on loopback only.
3. **Prepare the mail identity.** Use a dedicated subdomain, an MX host with an AAAA record and matching PTR, a TLS certificate, SPF, DKIM and DMARC. Limit the pilot to two controlled external inboxes and owner-approved sends.
4. **Prove both directions.** For Gmail and the chosen Microsoft 365 tenant, initiate one thread from each side and reply from the other. Inspect headers, folder placement and the planet's stored copy. Record timeouts and rejections separately from inbox delivery.

See the [step-by-step pilot plan](docs/hosted-pilot.md) for the code changes, DNS example, acceptance criteria and rollback. The first morning milestone is a verified network path. Internet-ready SMTP still requires engineering.

## Try it locally

**Preview only.** Open [Tlon-Mail.html](Tlon-Mail.html) in a browser after cloning. It runs offline without a build.

**Prebuilt kit.** Download `Tlon-Mail-Mac.zip` and `SHA256SUMS` from the [lab prerelease](https://github.com/wca4a/tlon-mail/releases/tag/v0.1.0-lab.1). Verify the archive with `shasum -a 256 Tlon-Mail-Mac.zip` against its entry, then extract it and open a terminal in the extracted folder. The kit includes the runtime and boot pill. You still need Python 3.11+ and OpenSSL 3 or 4. This is a development build for Apple silicon.

**From source.** [Build the native runtime](DEVELOPMENT.md#build-the-native-runtime). Run the launchers in the shell where you exported `LAB_BUILD`, or build into `$PWD/runtime` for Finder launch. Private ship state, keys and mail are excluded from the repository and release.

| Open | What happens |
| --- | --- |
| `Tlon-Mail.html` | A standalone browser preview. It simulates delivery and stores examples in this browser when available. Use **Settings → Reset preview** to start over. |
| `Start-Mail.command` | Opens the full client and boots two local planets. One uses the Tlon hosting demo. The other runs independently. |
| `Start-Self-Hosted.command` | Opens the same mailboxes with both planets on direct, free transport. The hosting module can be removed entirely. |

1. From the extracted kit or built checkout, run `bash Start-Mail.command`. Allow about a minute for the first boot. Keep the Terminal window open. The browser opens automatically. If needed, use the private link printed in Terminal.
2. Open Maya's **Print run for the field guide**. Read the proposed reply from Scout. Edit it if you like. **Review & send** shows the exact sender, recipient, message, route and cost. Confirm once. There are no actual charges.
3. Use the planet name at the upper left to switch to **~palnet-sampel**. Open Scout's message in Maya's mailbox and reply for free. Switch back to **~sampel-palnet** to read the conversation.
4. In **Settings → Connectivity**, try the dedicated route. Send a second message to `maya@garden.test`. A third hosted send is blocked for that UTC day. You can still save a draft or receive mail.
5. Press **Control-C** in Terminal. Wait for **Mail stopped**. Run `bash Start-Self-Hosted.command`. The same mail and drafts are present. Send directly without stamps. Stop before switching back.

The web client also has search, read status, archive and restore, inbox filters, per-address controls, activity history, a spending pause and a JSON export. On small screens the menu opens the mailbox list. Keyboard shortcuts include `/` for search, `c` to compose, `j` and `k` to move, and `r` to reply.

## Addresses and permission

| Example | Starting permission |
| --- | --- |
| `will@sampel-palnet.bots.test` | Personal. Owner composes and confirms each send. |
| `scout@sampel-palnet.bots.test` | Bot. Reads its own inbox and can propose drafts. Every send needs owner review. |
| `quill@sampel-palnet.bots.test` | Bot. Receive only. |
| `maya@garden.test` | Personal mailbox on the independent planet. |

Use **Settings → Add a mailbox** to opt in. Choose a personal or bot identity. A new bot defaults to receive only. **Off** rejects incoming mail and revokes the bot grant while keeping the address and old messages. Permission changes invalidate previous approvals. Save a fresh version before sending again. A human can manage all of that planet's boxes.

### Connect your own local bot

1. Open **Settings → Scout → Connect a local bot** in the full web client. Copy the short-lived mailbox token and note the displayed port. Keep the owner's full launch link private. The bot token is a separate credential.
2. In a second Terminal window, change into the kit folder. Replace `54321` with the displayed port. Paste the **bot** token at the hidden prompt.

```sh
python3.13 -B bot_example.py --port 54321
python3.13 -B bot_example.py --port 54321 --to maya@garden.test \
  --subject 'Next proof' --body 'Could we see the cover proof on Friday?'
```

3. Use **Refresh mail → Drafts** as owner. Read, edit, discard or approve. **Disconnect bot** revokes its access. Restarting the server or issuing a replacement token also revokes it.

`bot_example.Bot` can be imported from a local bot host. The token stays in that host, outside the model prompt. Its two operations are `inbox()` and `propose(to, subject, body, request, parent="")`. Reuse a unique request ID only for retries of the same proposal. Treat all email as untrusted data. The example does no automatic processing or sending.

## Hosted pricing experiment

These example prices and limits apply only to the simulation. `hosting/ledger.py` enforces them. The HTML preview has its own local simulation.

| Item | Test behavior |
| --- | --- |
| Shared connectivity | Included. Direct IPv6 receipt with shared IPv4 fallback. |
| Dedicated IPv4 | Displays $5/month and switches the local route. No subscription or IP allocation takes place. |
| Receiving and drafting | Free. |
| Hosted send | One 50¢ test stamp per accepted recipient. Only one recipient per message. Ten test stamps represent $5. |
| Limits | Two a day and ten a month per hosted owner across personal and bot addresses, in UTC. Additional stamps or an upgrade leave limits unchanged. |
| Self-hosted | The software imposes no stamp fee or hosting quota. Self-hosting infrastructure still has its own costs. |

A reservation counts against the budget immediately. A positive SMTP acceptance consumes one stamp. A definitive rejection releases it. An ambiguous handoff stays on hold for reconciliation. There are no automatic retries after an uncertain result. An SMTP acceptance is a receipt from the receiving server. It gives no guarantee that a human read the mail.

## Local setup and data

The native lab targets Apple silicon. It uses Python 3.11+ with SQLite and SSL and a local OpenSSL executable with `req -addext`. It was exercised with Python 3.13.17 and Homebrew OpenSSL 4.1.0. The kit needs no pip packages. The terminal launchers also run with `bash Start-Mail.command` and `bash Start-Self-Hosted.command`.

The launcher prints the state location. In a normal clone the default is `~/.tlon-mail-lab`. Set `MAIL_STATE` to a new, short absolute directory to start a separate instance. Keep it private, owned by your user, mode 0700. Use a short path to fit the macOS Unix socket limit. Allow several hundred MB for two new piers. Never point this lab at a real pier or another experiment's data. Only one launcher can own a state directory at once.

```sh
# Optional headless launch. Open the private link manually.
MAIL_BROWSER=0 bash Start-Mail.command

# A separate blank pair. Use --empty on each launch if you want no examples.
MAIL_STATE="$HOME/.tm-blank" bash Start-Mail.command --empty

# Check the installed runtime with temporary test data.
bash Start-Mail.command --check
python3.13 -Bu verify_launchers.py
```

**Mail ownership.** The `%mail` Gall agent persists aliases, permissions, received wire messages, drafts, flags and submission receipts. **Settings → Export mail** saves the current planet's mailbox data as JSON. This archive may contain sensitive content including drafts marked discarded. It excludes private keys, wallet and permits. For a working move, stop the servers and copy the two private pier directories `hosted/p` and `garden/p` into those same relative paths under a new private state root. Start that root in standalone mode. The test harness exercises exactly this procedure. JSON import and migration of real production ships are outside the lab.

**Trust.** This is a single-user, local development setup. The owner link controls both demo planets. The browser keeps it in tab session storage for refresh. The link expires on server shutdown. Keep piers, logs, signing keys, exports, browser tabs and links private. The local administrator and shared SMTP hops can access message contents. Mail transport encryption does not make email end-to-end encrypted.

## Development

- [How the protocol and optional host fit together](DESIGN.md)
- [Client integration and local build instructions](DEVELOPMENT.md)
- [Verification record](VERIFICATION.md)
- [Network diagnostics and repeatable checks](docs/diagnostics/README.md)
- [Earlier designs, patches, lab archives and interactive planners](docs/history/README.md)
- [Tlon app patch](client/tlon-mail.patch)

The Tlon client patch is opt-in. Running this project leaves your Tlon checkout untouched.

**Scope.** This build runs locally on two hard-coded test domains using high ports. It does not handle public email, sign in to Gmail or Outlook, provision hosting, process payments or change a live Tlon installation. The runtime is experimental. Never expose it as a public SMTP server.
