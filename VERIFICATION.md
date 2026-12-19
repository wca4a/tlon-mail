# Local verification record

Run on 18 December 2026 on an Apple silicon Mac. The tests used disposable fake ships, loopback sockets, generated test keys, mock credits and the local client. No user account, public MX, payment, application deployment or live email was used.

The most important check was the move. The transport suite stopped the two planets, copied just their pier directories to an empty state root, provisioned new keys and started the independent service. The exported mailbox data matched. A new message was delivered and verified directly while the original hosted budget was exhausted. A second test removed the hosting Python package from the independent application copy and restarted in both modes.

## Inputs

- Installed native runtime SHA-256 `fc410499216320e402d069d77537cdde83dbce5c4d5d1a9e935c3e8d365218c4`.
- Compared the Arvo and base-dev inputs against all 657 files and links in the local upstream archive at `88c6173048d61ebd86455f0c1a8ce8f8099cbe01`. No input differences. The fixture adds its own vane, agent and thread.
- The client patch applied to a disposable copy of the seven target files at `6ac81fb86d1a1389070ef8ded68de15582e8edb3`. All ten resulting files including the three additions matched. Reverse application checked cleanly.
- All ten changed TypeScript files transpiled. The isolated mail view and local adapter also passed strict TypeScript checks. A complete messenger build and native iOS and Android tests remain outstanding.
- The browser preview and full local web client exercised sending and receiving. Layout and dialog checks covered 320, 390, 540, 800, 820, 1056, 1120 and 1440 pixels. The preview used simulated local data. The local web and React Native Web checks used live test planets.

## Recorded results

These are the outputs from the installed kit. Reproduction commands are in [Development](DEVELOPMENT.md).

### Ledger and transport

```text
test_atomic_parallel_limit (test_ledger.LedgerTests.test_atomic_parallel_limit) ... ok
test_billing_separate_from_route (test_ledger.LedgerTests.test_billing_separate_from_route) ... ok
test_calendar_and_month (test_ledger.LedgerTests.test_calendar_and_month) ... ok
test_cost_recovers_on_failure (test_ledger.LedgerTests.test_cost_recovers_on_failure) ... ok
test_hold_and_credits (test_ledger.LedgerTests.test_hold_and_credits) ... ok

----------------------------------------------------------------------
Ran 5 tests in 0.036s

OK
PASS Empty planet, private owner endpoint, cross-origin rejection
PASS IPv6 direct and IPv4 shared receipt, envelope routing, closed relay, zero charges, scoped bot access
PASS Standalone bot example reads one mailbox and proposes a draft for human review
PASS Read-only inboxes, draft idempotency, single recipient, exact approval and credit idempotency
PASS Owner edits remain private to the owner and the active grant can be revoked
PASS Revocation, stale drafts, native refusal of missing, changed and expired permits
PASS SMTP refusal releases the reservation and does not consume the cap
PASS Large native snapshot, signed UTF-8 through hosted relay, one recipient, one debit, no replay
PASS Dedicated TCP passthrough, same address, no relay, pause, owner-wide cap survives downgrade
PASS Free on-planet reply, independent signature, archive and provider-free mailbox export
PASS Both native piers restarted, all messages and flags survived, no additional spend or delivery
PASS Moved stopped piers with no hosting service, all original messages identical, new free direct SMTP delivery
```

### Mode switching

```text
PASS packaged starter, seed mail, owner session and Ctrl-C shutdown
PASS same data, physical removal of hosting code, free direct send and unchanged ledger
PASS hosted relaunch, preserved correspondence and no extra delivery or charge
```

### Full web client

```text
PASS owner can issue and revoke a scoped bot token in the browser
PASS receipt, edited bot draft, one hosted send and one free reply across both inboxes
PASS filtering, archive, pause, direct route, downgrade, funding, daily limit and saved draft
PASS address creation, policy update, discard, JSON export, refresh and restored state
PASS 8 responsive widths, dialogs, no unexpected network requests or browser errors
```

### Isolated React Native Web view

```text
PASS React Native Web screen on local client origin, reject nonlocal URL, owner connection, paid review, direct reply, clear session
```

## Mac prerelease · v0.1.0-lab.1

The release uses a fresh Apple silicon build from the same pinned inputs and drivers as the original local kit. A neutral temporary build path keeps the operator's home directory out of the executable. Build paths affect the binary hash.

- Release executable SHA-256 `3c89c2eee4313514ec7598c8444f95625d3c1876783ab5feaddda6c49beaae62`.
- Boot pill SHA-256 `b4babd14e9f1acbdb421b3c31c215ee637ad6691b7e382b99c6fd8991e623708`.
- The rebuilt runtime passed the five ledger cases and the twelve transport checks above. The four offline diagnostic tests also passed. The IPv6 planner passed all four routing modes and input checks at 320, 390, 520, 755, 840, 1024 and 1380 pixels with no outgoing HTTP requests.
- See the [network observations](docs/diagnostics/README.md) for the separate DNS and connection attempts. Public SMTP delivery, hosted deployment, and inbox placement remain open.
