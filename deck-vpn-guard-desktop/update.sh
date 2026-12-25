#!/bin/bash
set -euo pipefail
export PATH=/usr/bin:/bin
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $(id -u) != 0 && $(id -un) == deck && $HOME == /home/deck ]] || { echo "Run as deck, without sudo."; exit 1; }
APP=/home/deck/.local/share/deck-vpn-guard-desktop
[[ -d "$APP" && ! -L "$APP" && -f "$APP/app.py" ]] || { echo "Desktop app not installed. Run install.sh instead."; exit 1; }
install -m 644 app.py client.py diagnostics.py tray.py "$APP/"
echo "Updated desktop UI and tray. No privileged files changed."
