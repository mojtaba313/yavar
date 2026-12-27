#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/yavar"
APPS_DIR="$HOME/.local/share/applications"
DESKTOP_FILE="$APPS_DIR/yavar.desktop"

mkdir -p "$APPS_DIR"

# Move any existing Super+Y (Meta+Y) binding out of the way first.
for f in "$APPS_DIR"/*.desktop; do
    [ -e "$f" ] || continue
    [ "$f" = "$DESKTOP_FILE" ] && continue
    if grep -q 'X-KDE-Shortcuts=.*Meta+Y' "$f"; then
        sed -i 's/Meta+Y/Meta+Shift+Y/g' "$f"
    fi
done

KGSS="$HOME/.config/kglobalshortcutsrc"
if [ -f "$KGSS" ]; then
    python3 - "$KGSS" <<'PY'
import re
import sys

path = sys.argv[1]
with open(path, "r", encoding="utf-8") as f:
    text = f.read()

# Move Meta+Y to Meta+Shift+Y without touching Meta+Shift+Y.
text = re.sub(r"Meta\+Y(?![A-Za-z0-9+])", "Meta+Shift+Y", text)

with open(path, "w", encoding="utf-8") as f:
    f.write(text)
PY
fi

# Install the application desktop entry.
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Yavar
Comment=Persian and English chat panel
Exec=python3 "$SCRIPT_DIR/yavar.py"
Icon=utilities-terminal
Categories=Utility;Chat;
Terminal=false
StartupNotify=false
NoDisplay=false
X-KDE-GlobalAccel-CommandShortcut=true
X-KDE-Shortcuts=Meta+Y
EOF

chmod +x "$DESKTOP_FILE"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 >/dev/null 2>&1 || true
fi

echo "Yavar installed."
echo "Desktop entry: $DESKTOP_FILE"
echo "Shortcut: Super+Y (Meta+Y)"
echo "If Super+Y was already used, that binding was moved to Super+Shift+Y."
echo "You may need to log out and back in for the shortcut to become active."