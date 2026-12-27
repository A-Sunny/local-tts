#!/usr/bin/env bash
# Adds "Local Voice Studio" to the Linux Mint application menu, so it can be
# started like any other program. Run it once:  ./install-menu-entry.sh
# Remove it again with:  rm ~/.local/share/applications/local-voice-studio.desktop
set -euo pipefail

HERE="$(dirname "$(readlink -f "$0")")"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"

cat > "$APPS/local-voice-studio.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Local Voice Studio
Comment=Offline voice cloning and text-to-speech studio
Exec="$HERE/start.sh"
Path=$HERE
Icon=audio-x-generic
Terminal=true
Categories=AudioVideo;Audio;
StartupNotify=false
EOF

update-desktop-database "$APPS" >/dev/null 2>&1 || true
echo "Added Local Voice Studio to the application menu."
echo "Start it from the menu, or with:  $HERE/start.sh"
