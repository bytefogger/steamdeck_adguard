#!/bin/bash
# Emergency local recovery. Leaves the signed CLI and its profile intact.
set -u
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
[[ ${EUID} == 0 ]] || { echo 'Run with sudo.'; exit 1; }
ROOT=/home/.deck-vpn-guard
DROP=/etc/systemd/system/NetworkManager.service.d/deck-vpn-guard.conf
# First remove only our dependency so stopping it cannot stop NetworkManager.
rm -f -- "$DROP" || exit 1
systemctl daemon-reload || exit 1
systemctl disable --now deck-vpn-guard.service || true
if systemctl is-active --quiet deck-vpn-guard.service; then echo 'Guard service still active. Stop here.'; exit 1; fi
if [[ -x $ROOT/adguardvpn-cli ]]; then
  env HOME="$ROOT" AGVPN_CLI_DATA_PATH="$ROOT/profile" XDG_DATA_HOME="$ROOT" "$ROOT/adguardvpn-cli" disconnect || true
fi
if nft list tables | grep -Fxq 'table inet deck_vpn_guard'; then nft delete table inet deck_vpn_guard || exit 1; fi
systemctl start NetworkManager || exit 1
# Reset only our flags. Do not remove any credentials or other application data.
if [[ -d $ROOT && ! -L $ROOT && $(stat -c '%u' "$ROOT") == 0 ]]; then
  printf '%s\n' '{"lock":false,"auto":false,"location":""}' > "$ROOT/settings.json"
  chmod 600 "$ROOT/settings.json"
fi
echo 'Guard disabled; normal networking allowed. If needed, reboot normally.'
