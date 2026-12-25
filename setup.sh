#!/bin/bash
# Explicit local installation; no network downloads, no SteamOS readonly changes.
set -euo pipefail
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
ROOT=/home/.deck-vpn-guard
UNIT=/etc/systemd/system/deck-vpn-guard.service
DROP=/etc/systemd/system/NetworkManager.service.d/deck-vpn-guard.conf
[[ ${EUID} == 0 ]] || { echo 'Run this script with sudo.'; exit 1; }
for c in nft gpg python3 systemctl install; do command -v "$c" >/dev/null || { echo "Missing $c"; exit 1; }; done
[[ $(stat -fc %T /sys/fs/cgroup) == cgroup2fs ]] || { echo 'cgroup v2 is required'; exit 1; }
systemctl is-active --quiet NetworkManager || { echo 'NetworkManager is not active. Stop here.'; exit 1; }
CG=$(systemctl show -p ControlGroup --value NetworkManager.service)
[[ $CG == /system.slice/NetworkManager.service ]] || { echo "Unexpected NetworkManager cgroup: $CG"; exit 1; }
# Check the actual nft parser, kernel's socket cgroupv2 support and filter hooks only; never commit this table.
PREFLIGHT=deck_vpn_preflight_$$
nft -c -f - <<EOF
table inet $PREFLIGHT {
 chain output {
  type filter hook output priority -150; policy drop;
  oifname "lo" accept
  oifname "deckvpn0" accept
  socket cgroupv2 level 2 "system.slice/NetworkManager.service" accept
  ip daddr { 255.255.255.255, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16 } udp sport 68 udp dport 67 accept
  ip6 daddr { fe80::/10, ff02::/16 } udp sport 546 udp dport 547 accept
  ip6 daddr { fe80::/10, ff02::/16 } icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert } accept
 }
 chain forward { type filter hook forward priority -150; policy drop; }
}
EOF
echo 'Firewall syntax and kernel preflight passed.'
[[ ${1:-} != --check-only ]] || exit 0
[[ $# == 1 && -f $1 ]] || { echo 'Usage: sudo bash setup.sh /absolute/path/to/official-cli.tar.gz'; exit 1; }
[[ $(uname -m) == x86_64 ]] || { echo 'Expected Steam Deck x86_64.'; exit 1; }
[[ $(stat -c '%u' /home) == 0 && ! -L /home ]] || { echo 'Unexpected /home ownership.'; exit 1; }
# Refuse to overwrite any existing installation or unrelated firewall table.
for p in "$ROOT" "$UNIT" "$DROP"; do [[ ! -e $p && ! -L $p ]] || { echo "Already exists: $p. Stop and use recovery."; exit 1; }; done
if nft list tables | grep -Fxq 'table inet deck_vpn_guard'; then echo 'Existing firewall table. Stop and use recovery.'; exit 1; fi
TMP=$(mktemp -d)
cleanup(){ rm -rf -- "$TMP"; }
trap cleanup EXIT
python3 - "$1" "$TMP" <<'PY'
import sys, tarfile, pathlib, shutil
with tarfile.open(sys.argv[1], 'r:gz') as t:
    for name in ('adguardvpn-cli','adguardvpn-cli.sig'):
        hits=[m for m in t.getmembers() if pathlib.PurePosixPath(m.name).name==name]
        if len(hits)!=1 or not hits[0].isfile() or not (0<hits[0].size<100_000_000): raise SystemExit('Unexpected archive contents')
        with t.extractfile(hits[0]) as src, open(pathlib.Path(sys.argv[2])/name,'xb') as dst: shutil.copyfileobj(src,dst)
PY
mkdir -m 700 "$TMP/gnupg"
gpg --homedir "$TMP/gnupg" --no-options --batch --import service/adguard.gpg >/dev/null
gpg --homedir "$TMP/gnupg" --no-options --batch --no-auto-key-retrieve --status-fd 1 --verify "$TMP/adguardvpn-cli.sig" "$TMP/adguardvpn-cli" > "$TMP/signature.status"
# Pin AdGuard's published fingerprint, never merely a locally imported key's user name.
grep -Eq '^\[GNUPG:\] VALIDSIG 28645AC9776EC4C00BCE2AFC0FE641E7235E2EC6 ' "$TMP/signature.status" || { echo 'Signature fingerprint mismatch.'; exit 1; }
echo 'Verified AdGuard signature.'
install -d -o root -g root -m 700 "$ROOT" "$ROOT/profile"
install -o root -g root -m 700 "$TMP/adguardvpn-cli" "$ROOT/adguardvpn-cli"
install -o root -g root -m 600 service/guard.py "$ROOT/guard.py"
install -o root -g root -m 700 recovery.sh "$ROOT/recovery.sh"
printf '%s\n' '{"lock":false,"auto":false,"location":""}' > "$ROOT/settings.json"
chmod 600 "$ROOT/settings.json"
# Set cleanup if service install/start fails; guard is initially off; do not touch other firewall tables.
rollback(){
  echo 'Setup failed; removing only our service and NetworkManager dependency.' >&2
  rm -f -- "$DROP" "$UNIT"
  systemctl daemon-reload || true
  systemctl stop deck-vpn-guard.service || true
  systemctl disable deck-vpn-guard.service || true
  systemctl start NetworkManager || true
}
trap 'rollback' ERR
install -o root -g root -m 644 service/deck-vpn-guard.service "$UNIT"
install -d -o root -g root -m 755 "$(dirname "$DROP")"
install -o root -g root -m 644 service/deck-vpn-guard-network.conf "$DROP"
systemctl daemon-reload
systemctl enable --now deck-vpn-guard.service
trap - ERR
echo 'Service installed. Guard and boot auto-connect are OFF.'
echo 'Next: sudo env HOME=/home/.deck-vpn-guard AGVPN_CLI_DATA_PATH=/home/.deck-vpn-guard/profile XDG_DATA_HOME=/home/.deck-vpn-guard /home/.deck-vpn-guard/adguardvpn-cli login'
