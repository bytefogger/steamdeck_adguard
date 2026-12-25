#!/bin/bash
# Update only the locally installed helper; preserve credentials and configuration.
set -euo pipefail
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
ROOT=/home/.deck-vpn-guard
[[ $EUID == 0 ]] || { echo 'Run with sudo.'; exit 1; }
[[ -d $ROOT && ! -L $ROOT && $(stat -c '%u' "$ROOT") == 0 && -f $ROOT/guard.py ]] || { echo 'Existing helper not found.'; exit 1; }
# Guard must be off and auto-connect disabled while changing the helper.
python3 - "$ROOT/settings.json" <<'PY'
import json,sys
p=json.load(open(sys.argv[1]))
if p.get('lock') is not False or p.get('auto') is not False:
    raise SystemExit('Turn OFF firewall guard and auto-connect in Decky before upgrading.')
PY
if nft list tables | grep -Fxq 'table inet deck_vpn_guard'; then echo 'Firewall still installed; disable guard before upgrade.';exit 1;fi
# Directly stop the old official CLI controller if still running, then preserve its code.
env HOME="$ROOT" AGVPN_CLI_DATA_PATH="$ROOT/profile" XDG_DATA_HOME="$ROOT" "$ROOT/adguardvpn-cli" disconnect || true
cp -p -- "$ROOT/guard.py" "$ROOT/guard.py.pre-beta"
install -o root -g root -m 600 service/guard.py "$ROOT/guard.py"
if ! systemctl restart deck-vpn-guard.service; then
  echo 'New helper did not start; restoring previous helper.' >&2
  install -o root -g root -m 600 "$ROOT/guard.py.pre-beta" "$ROOT/guard.py"
  systemctl restart deck-vpn-guard.service || true
  systemctl start NetworkManager.service || true
  exit 1
fi
systemctl start NetworkManager.service
echo 'Updated backend. Install the matching new ZIP in Decky. AdGuard login is unchanged.'
