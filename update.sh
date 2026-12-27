#!/usr/bin/env bash
# Local Voice Studio - update to the latest version without touching your data.
#
#   ./update.sh           pull the latest code from the git remote
#   ./update.sh --start   pull, then start the app
#
# Models, voices, clips and settings live in data/ (or LOCAL_VOICE_STUDIO_DATA),
# which git ignores: updating never removes or overwrites them.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if [ ! -d .git ]; then
    echo "This folder is not a git clone, so it cannot be updated this way." >&2
    echo "Clone the repository again and move your old data/ folder into the new copy." >&2
    exit 1
fi

before="$(git rev-parse --short HEAD)"
git pull --ff-only
after="$(git rev-parse --short HEAD)"
if [ "$before" = "$after" ]; then
    echo "Already up to date ($after)."
else
    echo "Updated $before -> $after."
    # The running app keeps the old server code in memory until it is restarted.
    if pgrep -f "app/main.py" >/dev/null 2>&1; then
        pkill -f "app/main.py" 2>/dev/null || true
        sleep 1
        echo "Stopped the running app so the new version loads."
    fi
fi

if [ "${1:-}" = "--start" ]; then
    shift
    exec ./start.sh "$@"
fi
echo "Start the app with:  ./start.sh"
