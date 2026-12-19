# An email address for each Tlonbot

Put one `%mail` app on the owner’s planet. Give each bot a separate address, inbox and sending policy. Run a shared SMTP relay for the Internet-facing part. The first version could offer **Review reply** in a private bot conversation.

A supplier sends Scout a note about oak samples. Scout shows the owner the message and a suggested answer in Tlon. The owner sees the exact From, recipients, subject and body. Sending the approved answer keeps the supplier in their existing email thread. Quill never needs access to that conversation.

## The split

| Where | Responsibility |
| --- | --- |
| Tlon relay | Point the bot domain’s MX records here. Receive SMTP, check sender authentication, filter spam, parse MIME and keep a durable queue while a ship is offline. Accept submissions only from the planet authorized for that address. Track bounces and complaints. |
| Owner’s planet | Resolve each authorized alias to a stable bot identity. Keep message text, thread links, draft versions, permissions and send receipts in `%mail`. Deliver only the selected message or thread to a constrained Harness session. |
| Messenger | Show a private review card with the exact proposed email. Offer **Send**, **Edit** and **Dismiss**. An edit requires a fresh approval. |

One shared domain works for many planets. For example, `scout.sampel-palnet@bots.example.com` can route to the Scout mailbox on `~sampel-palnet`. An alias can later point to a different authorized bot without transferring all past mail. Keep the mailbox ID stable and grant access to historical mail separately.

[Stock Vere’s I/O drivers](https://github.com/urbit/vere/blob/develop/pkg/vere/auto.c#L475-L502) provide HTTP and local IPC. [Lick](https://docs.urbit.org/urbit-os/kernel/lick) connects to Unix processes. Accepting [public SMTP on TCP port 25](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.5.4.2) directly would need an additional TCP bridge or runtime support. A self-hosted SMTP daemon next to Vere could replace the shared relay. A Gall app can also [pull a relay queue over HTTPS](https://docs.urbit.org/build-on-urbit/core-academy/ca09), so each planet can remain behind its existing network setup. No IMAP service is needed for a bot that uses the native mailbox.

## What the local test established

- Two SMTP messages used the same visible recipient and Message-ID. The relay preserved each envelope recipient. The planet stored the messages in the right inboxes.
- Real `%mail` and `%harness` agents exchanged native messages. Repeating each request produced one model call per session. Each request contained its own sample text and excluded the other sample text.
- The test operator approved Scout’s exact draft. Changes to recipient, text, subject, parent message or Harness effect were rejected. Revoking Scout’s access also blocked a previously approved send until the test restored access. Quill’s draft stayed pending.
- After shutdown, the loopback relay queued a third message. On restart, both drafts survived and the queued message entered Scout’s inbox once.
- The SMTP sink received one Scout reply with the expected [thread headers](https://www.rfc-editor.org/rfc/rfc5322.html#section-3.6.4). Another restart preserved the receipt.

The model returned predetermined text. Approval was scripted. The aliases used separate Harness sessions, with no live moon provisioning, public email, real external model or production changes. The test used local ship privileges for the controller. It does not prove tenant isolation or reliable submission to Internet providers.

## First live pilot

1. **Use a separate sending domain and credentials.** Evaluate [inbound routes](https://documentation.mailgun.com/docs/mailgun/user-manual/receive-forward-store/receive-http) behind a dedicated queue. Verify provider callbacks, disable tracking, configure [SPF, DKIM and DMARC](https://support.google.com/mail/answer/81126?hl=en) and set volume limits. Keep access to login and account-recovery mail separate. A relay sees plaintext mail, and model providers see whatever text is selected for inference.
2. **Start with one owner and two allowlisted correspondents.** A planet should fetch its own queue with a scoped credential and acknowledge only after durable storage. Keep stable delivery IDs per mailbox across retries. Do not use the visible To field or Message-ID as proof of routing or identity.
3. **Default to draft-only.** External mail is untrusted content. Give each thread a restricted [Harness binding](https://github.com/tloncorp/tlon-apps/blob/develop/packages/harness/docs-refs/hands.md), without private owner memory, unrelated search, automatic tool access or authority to send. Check the owner independently in Tlon and recheck current grants before dispatch. [OWASP guidance](https://genai.owasp.org/llm2026/llm032026-excessive-agency/) explains why approval belongs outside the model.
4. **Measure the full delivery path.** Confirm a reply threads correctly in a real mailbox. Reconcile uncertain submissions before retrying and distinguish provider acceptance from a bounce or delivery. Test an offline planet, revoked bot, repeated webhook and attempted automatic reply loop.
5. **Bound retention.** Start with small text messages. Large MIME bodies and attachments belong in private storage with expiring access, size limits and explicit retention. Account for [Urbit event logs and snapshots](https://docs.urbit.org/build-on-urbit/core-academy/ca06) as well as model transcripts before promising deletion.
