# Development and verification

Run commands from the repository root. Use the [Apple silicon kit](https://github.com/wca4a/tlon-mail/releases/tag/v0.2.0-lab.1) or [build the native runtime](#build-the-native-runtime) to run the planet tests. Use a new test directory for every independent experiment. All scripts below operate on local test identities. Do not provide a real pier, credentials or a real public domain.

## Check the local build

```sh
bash Start-Mail.command --check
python3.13 -Bu verify_launchers.py
python3.13 -Bu verify_smtp.py
python3.13 -Bu verify_files.py
```

These checks use temporary directories, both loopback address families, disposable test keys and newly booted fake ships. Run them with Python assertions enabled. They do not use the owner's mail state.

| Command | Coverage |
| --- | --- |
| `Start-Mail.command --check` | Offline storage, ledger and network diagnostic cases followed by native SMTP, scoped access, paging, restart and a stopped-pier move. |
| `verify_launchers.py` | Runs both launchers and removes the hosting package from an independent test copy. |
| `verify_smtp.py` | Connects the native sender to an independently scripted MX. Exercises multiline replies before and after TLS, source IP, failure codes, lost replies, queued sends and permission changes. |
| `verify_files.py` | Tests the owner and bot APIs, signature verification, delayed hosted receipts, 1 MiB direct transfer, export, v1 and v2 import and explicit reapproval. |

All clients treat incoming mail and file names as untrusted. Use non-sensitive test inputs only. Local downloads have no malware scanner. Back up the whole stopped pier, including `p/.urb/mail`, as well as any export you need to keep. For the old state format use the [migration steps](README.md#local-setup-and-data).

`MAIL_BROWSER=0` suppresses automatic browser opening. `MAIL_OPENSSL` selects the executable used for local certificate and key generation. `LAB_BUILD` can point to a replacement runtime. The runtime consists of `urbit`, `brass.pill`, `arvo/` and `base-dev/`. The optional HTTP port is configured with `--port`. Imported test modules use only the Python standard library.

## Build the native runtime

Git tracks the build inputs and instructions. The Mac ZIP includes the compiled executable, boot pill and kernel inputs. Both the repository and ZIP exclude signing keys, piers and local databases. The standalone HTML file can be opened separately without building anything. For a native rebuild use an Apple silicon development Mac with Git, Zig 0.15.2, tar, patch, shasum, Python and OpenSSL. Zig may need to fetch or use a cache of upstream dependencies. Use full paths without spaces for the four build inputs and keep LAB_BUILD absent until the script creates it.

| Input | Tested reference |
| --- | --- |
| `VERE_SOURCE` | A local Git repository with [urbit/vere at 697fc95](https://github.com/urbit/vere/tree/697fc95ddd5fb787e1f71d8a383a2587f1538c94). The script archives this exact commit. |
| `URBIT_SOURCE` | Extracted [urbit/urbit at 88c6173](https://github.com/urbit/urbit/tree/88c6173048d61ebd86455f0c1a8ce8f8099cbe01) with `pkg/arvo` and `pkg/base-dev`. Preserve relative symlinks. |
| `BRASS` | The matching 23,389,629-byte `brass.pill`, SHA-256 `b4babd14e9f1acbdb421b3c31c215ee637ad6691b7e382b99c6fd8991e623708`. A Git LFS pointer cannot boot. |

```sh
export VERE_SOURCE="$HOME/src/vere"
export URBIT_SOURCE="$HOME/src/urbit"
export BRASS="$HOME/src/brass.pill"
export LAB_BUILD="$HOME/tm-boot"
bash protocol/prepare.sh
bash Start-Mail.command --check
bash Start-Mail.command
```

`prepare.sh` checks the pill and kernel input hashes, applies the two Vere patches in the disposable archive, copies the driver and installs the test vane. New test boots stage `%mail` and its local action thread in a private copy of the base desk. The small `protocol/mail/desk.bill` records the agent identity. This is a matched kernel and runtime experiment. Copying only the desk to a stock ship will not install SMTP. Rebuild and create a fresh test state after protocol edits. An existing pier keeps its installed code.

## Opt-in Tlon client patch

`client/tlon-mail.patch` targets [tloncorp/tlon-apps at 6ac81fb](https://github.com/tloncorp/tlon-apps/tree/6ac81fb86d1a1389070ef8ded68de15582e8edb3). It includes the screen, view and API adapter, a disabled-by-default `planetMailLab` flag, the Settings row, wide and narrow navigation, route types and links. The five additions, including separate browser and Expo file helpers, are also provided in `client/` for inspection. The patch includes those files already.

Use a disposable development checkout of the reference revision for integration. Check with `git apply --check /absolute/path/to/client/tlon-mail.patch`. Apply with `git apply /absolute/path/to/client/tlon-mail.patch` only in that development copy. Enable **Local planet mail** in **Experimental features**, then use **Settings → Mail**. The link format is restricted to the local loopback server. The screen drops its in-memory session on disconnect or while unfocused. The owner link stays out of navigation state.

For a web client on the same Mac, authorize just its actual development origin. For example, if the app is served on `http://127.0.0.1:3100`, run the following.

```sh
MAIL_BROWSER=0 bash Start-Mail.command --client-origin http://127.0.0.1:3100
```

Paste the launcher's private link into the local screen. The server also serves the full browser UI on its own origin. A hosted web client or a physical phone cannot use the Mac's loopback address as its own local server. The test screen is for local development. A real client needs a ship-authenticated endpoint instead of this fixture. Mailbox creation, grants, route settings and the postage wallet are managed in the full web client.

## Browser tests

The following optional checks need Node, Playwright with Chromium, and React Native Web dependencies. The verification run used Node 26.13.0, esbuild 0.27.3, React and React DOM 19.2.3, React Native 0.85.3, React Native Web 0.21.2 and TypeScript 5.9.3. Point `MAIL_NODE_MODULES` to a directory with the installed UI dependencies and `PLAYWRIGHT_PATH` to the installed Playwright module if it is outside local Node resolution.

```sh
export MAIL_NODE_MODULES="$HOME/src/tlon-apps/node_modules"
export PLAYWRIGHT_PATH="$HOME/src/tests/node_modules/playwright"
python3.13 -Bu verify_client.py
node tests/build-native-web.cjs "$HOME/tm-view-check"
python3.13 -Bu verify_native_web.py --client "$HOME/tm-view-check"
node tests/client.cjs ./Tlon-Mail.html
node tests/ipv6-planner.cjs
```

Use a fresh output folder for `tests/build-native-web.cjs`. Its compiled test view runs the isolated component, API adapter and browser file helper. It does not exercise the iOS share sheet or Android directory picker. No Tlon login, existing account, backend or installed application is modified. The tests use fresh temporary piers. Browser checks allow local resources only.

## Dependencies and limits

The local Mac kit contains a test-only build of Vere and upstream boot files. The system OpenSSL command used by Python is separate from the TLS code linked into the runtime. Keep this build on loopback. Relevant source notices are in `protocol/vere/LICENSE.txt`, `licenses/Urbit.txt` and `licenses/Sigil.txt`. For packaging or release beyond this local evaluation, review upstream distribution and dependency notices and use a maintained TLS stack.

## Internet pilot

The local launcher and its patch set target fake ships. Use [the hosted pilot checklist](docs/hosted-pilot.md) to scope a separate runtime and the [diagnostics guide](docs/diagnostics/README.md) to check the hosting network. No pilot code is enabled by these launchers.
