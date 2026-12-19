# Earlier experiments

These are snapshots from December 18, 2026. Each describes its own test, so addresses, architecture and limits vary. The current implementation lives in [protocol](../../protocol). Use the [hosted pilot checklist](../hosted-pilot.md) for the next test. The older patch files below belong to the single-planet lab.

| Experiment | What it established | Saved materials |
| --- | --- | --- |
| First mailbox | Mail stored in Gall with a local SMTP fixture | [Notes](Planet-Mail.md) · [Preview](Bot-Mail.html) · [Lab ZIP](https://github.com/wca4a/tlon-mail/releases/download/v0.1.0-lab.1/Planet-Mail-Lab.zip) |
| Single-planet SMTP | An Arvo vane can drive the native SMTP device | [Notes](Native-SMTP.md) · [Illustration](SMTP-on-a-Planet.html) · [Arvo patch](arvo-smtp.patch) · [Vere patch](vere-smtp.patch) · [Lab ZIP](https://github.com/wca4a/tlon-mail/releases/download/v0.1.0-lab.1/Native-SMTP-Lab.zip) |
| Direct mail | Two local planets can exchange signed mail directly | [Design](Direct-Bot-Mail.md) · [Planner](Bot-Mail-Planner.html) · [Lab ZIP](https://github.com/wca4a/tlon-mail/releases/download/v0.1.0-lab.1/Direct-Bot-Mail-Lab.zip) |
| IPv6 routing | Per-planet IPv6 with different IPv4 options | [Interactive planner](../IPv6-Mail-Planner.html) · [DNS and connection evidence](../diagnostics/README.md) |

Open the HTML files locally after cloning or extracting the [release](https://github.com/wca4a/tlon-mail/releases/tag/v0.1.0-lab.1). The planners work offline. Their example prices and address counts are illustrative.
