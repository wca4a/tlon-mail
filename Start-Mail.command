#!/bin/bash
# Tlon Mail · local two-planet lab for Apple silicon
set -euo pipefail
umask 077
cd "$(dirname "$0")"
kit="$(pwd -P)"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
runtime="${LAB_BUILD:-$kit/runtime}"
if [[ ! -x "$runtime/urbit" || ! -r "$runtime/brass.pill" ]]; then
  echo "The local runtime is missing. Open README.md for the source build steps." >&2
  exit 1
fi
if [[ "$runtime" == "$kit/runtime" && "$(uname -m)" != arm64 ]]; then
  echo "The bundled runtime needs an Apple silicon Mac. See README.md." >&2
  exit 1
fi
py="$(command -v python3.13 || command -v python3 || true)"
if [[ -z "$py" ]] || ! "$py" -B -c 'import ssl, sqlite3, sys; assert sys.version_info >= (3, 11)' 2>/dev/null; then
  echo "Use Python 3.11 or newer with sqlite3 and ssl. Tested on Python 3.13." >&2
  exit 1
fi
export MAIL_OPENSSL="${MAIL_OPENSSL:-$(command -v openssl || true)}"
if [[ -z "$MAIL_OPENSSL" ]] || ! "$MAIL_OPENSSL" req -help 2>&1 | grep -q -- '-addext'; then
  echo "Set MAIL_OPENSSL to an OpenSSL 3 or 4 executable. See README.md." >&2
  exit 1
fi
if [[ "${1:-}" == "--check" ]]; then
  "$py" -B -m unittest discover -s tests -v
  exec "$py" -Bu verify.py --build "$runtime"
fi
if [[ -n "${MAIL_STATE:-}" ]]; then
  state="$MAIL_STATE"
elif [[ "$kit" == */outputs/Tlon-Mail-Mac && -d "$kit/../../work/postage" ]]; then
  state="$(cd "$kit/../../work/postage" && pwd -P)/maildata"
else
  state="$HOME/.tlon-mail-lab"
fi
echo "Mail data: $state"
if [[ "${MAIL_BROWSER:-1}" == 1 ]]; then
  set -- --open "$@"
fi
exec "$py" -Bu server.py --state "$state" --build "$runtime" "$@"
