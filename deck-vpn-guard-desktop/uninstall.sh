#!/bin/bash
set -euo pipefail
[[ $(id -u) != 0 && $(id -un) == deck && $HOME == /home/deck ]] || { echo 'Run as deck, without sudo.'; exit 1; }
# Close the desktop app before running. Existing VPN backend is retained.
sudo rm -f -- /home/.deck-vpn-guard/desktop-bridge.py
rm -f -- /home/deck/.local/share/applications/deck-vpn-guard-desktop.desktop
rm -rf -- /home/deck/.local/share/deck-vpn-guard-desktop
echo 'Desktop app removed. Decky and the VPN service are unchanged.'
