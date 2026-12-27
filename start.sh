#!/usr/bin/env bash
# Local Voice Studio - launcher for Linux Mint (and other Ubuntu-based desktops).
#
# Runs the app with the Python 3 the system already has (3.10 or newer). Nothing
# is installed into the system: the engines, models and the private Python that
# OmniVoice uses are all kept inside the app's own "data" folder.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
    echo "Python 3 is needed. Install it with:  sudo apt install python3" >&2
    exit 1
fi
if ! "$PY" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "Python 3.10 or newer is needed (found $("$PY" --version 2>&1))." >&2
    echo "On Linux Mint 21 or older:  sudo apt install python3.10" >&2
    exit 1
fi

exec "$PY" app/main.py "$@"
