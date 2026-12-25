#!/bin/bash
set -euo pipefail
export PATH=/usr/bin:/bin
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $(id -u) != 0 && $(id -un) == deck && $HOME == /home/deck ]] || { echo "Run as deck, without sudo."; exit 1; }
/usr/bin/python3 -c 'import tkinter' || { echo "Tkinter is unavailable."; exit 1; }
command -v pkexec >/dev/null || { echo "pkexec is unavailable."; exit 1; }
ROOT=/home/.deck-vpn-guard
APP=/home/deck/.local/share/deck-vpn-guard-desktop
LAUNCHER=/home/deck/.local/share/applications/deck-vpn-guard-desktop.desktop
[[ ! -L "$ROOT" ]] && sudo test -d "$ROOT" && sudo test -f "$ROOT/guard.py" && [[ $(sudo stat -c '%u' "$ROOT") == 0 ]] || { echo "Existing VPN backend not found. Install Deck VPN Guard first."; exit 1; }
sudo test ! -L "$ROOT/desktop-bridge.py" || { echo "Unexpected bridge symlink. Stop here."; exit 1; }
# The only privileged installation is this narrow, root-owned session helper.
sudo install -o root -g root -m 755 bridge.py "$ROOT/desktop-bridge.py"
install -d -m 700 "$APP"
install -m 644 app.py client.py diagnostics.py tray.py "$APP/"
install -d "$(dirname "$LAUNCHER")"
cat > "$LAUNCHER" <<'EOF'
[Desktop Entry]
Type=Application
Name=Deck VPN Guard
Comment=Control the existing AdGuard VPN connection
Exec=/usr/bin/python3 /home/deck/.local/share/deck-vpn-guard-desktop/app.py
Icon=security-high
Terminal=false
Categories=Network;Utility;
StartupNotify=true
EOF
chmod 644 "$LAUNCHER"
echo "Installed. Open Deck VPN Guard from the desktop application menu."
echo "This does not restart the VPN, change NetworkManager, or install another service."
