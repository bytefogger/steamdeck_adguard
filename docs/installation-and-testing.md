# Installation, recovery and testing

## Updating from 0.2.0

0.2.2 changes only the Decky frontend and its on-demand test bridge. If the 0.2.0 backend is already installed, install the new ZIP directly in Decky. Do not rerun setup or upgrade; your VPN settings, service and login are unchanged.


Personal experimental Decky plugin controlling the official AdGuard VPN Linux CLI. It includes a separately managed, default-drop Linux firewall service. **Do not treat this build as verified leak protection.** The Decky TypeScript build and mocked backend and IP-probe tests passed. The firewall syntax preflight, service installation, UI load, and account login were tested on a Steam Deck; direct IPv4 connect worked in a short test. End-to-end v2 control, packet leak protection, reconnect and boot behavior are not yet verified.

## Design

* The Decky panel offers connect/disconnect, server selection, startup auto-connect, firewall enable/disable, and an on-demand public IP check. Control talks to a root-owned Unix socket. The optional IP check runs curl via the ordinary deck user outside the VPN cgroup and queries ipify.org (IPv4/IPv6), Cloudflare (direct IPv4 without DNS), and IPLeak.net (approximate IPv4 exit city, country, ISP, and ASN). The location selector fetches a fresh server list on opening. The external test button opens https://ipleak.net/ in the system browser; DNS/WebRTC testing depends on that browser. Those services see your public IP; no requests are made for this feature until you press the button. No arbitrary commands, background update downloads or credential collection.
* `deck-vpn-guard.service` owns the VPN process in a dedicated systemd cgroup. The signed official CLI runs using the normal background `connect -y -4` command and the service polls the CLI status to retry on a disconnected state. The IPv4 outer transport is forced after IPv6 health-check failures during initial testing. A unique TUN interface (`deckvpn0`) and a clean, separate profile avoid inherited exclusions.
* The independent `inet deck_vpn_guard` nftables table has default-drop output and forward chains. It permits loopback, the named tunnel, the VPN service's cgroup (for encrypted outer connections and provider control traffic), narrow DHCP and IPv6 neighbor discovery. It does NOT allow all root traffic, established ordinary connections, or all private subnets. No global firewall flush. Root or other privileged software could still modify firewall rules. The official closed-source CLI is trusted to honor its VPN routing and no exclusions. This does not hide traffic from the VPN provider itself.
* Lock remains active when VPN disconnects or changes location. The helper is independent of Decky and checks its dedicated table. Auto-connect is a separate persistent setting. A NetworkManager dependency orders guard initialization before normal NetworkManager-managed networking at boot. Early initramfs/unmanaged networking, race conditions, CLI bugs, sleep/resume and external firewall rewrites are not experimentally verified. Boot or helper failure can block networking until manual recovery. Never assume a green UI proves privacy.

## First-time install (local keyboard and known sudo password required)

1. Download this ZIP locally and extract it, keeping the original ZIP for Decky's installer. In Desktop Mode Konsole `cd` into the extracted `deck-vpn-guard` folder (e.g. `cd ~/Downloads/deck-vpn-guard`). Review the readable code if desired.
2. **Disconnect any existing VPN, and turn off auto-connect/uninstall the old unofficial Decky AdGuard plugin first.** Do not run both controllers simultaneously. Close sensitive applications. Keep this README available offline.
3. Run a read-only kernel/firewall preflight: `sudo bash setup.sh --check-only`. If it fails, do NOT install and share the error. This performs an nftables check-only transaction, and doesn't install anything.
4. From the official release page download the x86_64 **v1.9.4** tarball: https://github.com/AdguardTeam/AdGuardVPNCLI/releases/tag/v1.9.4 (asset `adguardvpn-cli-1.9.4-linux-x86_64.tar.gz`). Do not extract the tarball. Verify you are downloading from AdGuard's repository. This separate download avoids bundling proprietary software.
5. Install the local helper with an absolute tarball path:
   ```bash
   sudo bash setup.sh "$HOME/Downloads/adguardvpn-cli-1.9.4-linux-x86_64.tar.gz"
   ```
   This verifies the AdGuard signature against the pinned fingerprint, installs a root-owned helper, profile and systemd service under `/home/.deck-vpn-guard` and `/etc/systemd/system`, and installs a NetworkManager dependency. No OS write-protection changes, no automatic downloads; initially **guard and auto-connect are OFF**. If the script errors, stop and send the error. Do not retry blindly.
6. Authenticate the official CLI separately (no password inside the plugin):
   ```bash
   sudo env HOME=/home/.deck-vpn-guard AGVPN_CLI_DATA_PATH=/home/.deck-vpn-guard/profile XDG_DATA_HOME=/home/.deck-vpn-guard /home/.deck-vpn-guard/adguardvpn-cli login
   ```
   Open the official login link on your phone if necessary. Do not share login links, codes or credentials. Finish login before enabling guard.
7. In Gaming Mode open Decky -> Settings -> Enable Developer Mode -> Developer -> Install Plugin from ZIP File. Pick the original **deck-vpn-guard-0.2.2.zip**. Use Deck VPN Guard. Select a location or Fastest, connect with guard OFF, verify VPN IP. Then enable guard and run the live tests below before relying on it. Turn on boot auto-connect only after these tests.

### Emergency recovery (offline)

If internet stops unexpectedly, use Desktop Mode Konsole, local keyboard, and run:

```bash
sudo /home/.deck-vpn-guard/recovery.sh
```

This removes our NetworkManager dependency, stops/disables our service, disconnects our CLI, deletes **only** the `deck_vpn_guard` table, starts NetworkManager, and clears our auto/lock settings. It retains the profile and credentials. If the helper never installed successfully use the extracted `sudo bash recovery.sh`. A normal reboot may be needed. After recovery the plugin will show unavailable; do not assume VPN protection. Uninstall the Decky panel separately after running recovery. Do not delete the panel alone while expecting the persistent guard to be removed.

If any error occurs, stop and share it; do not erase or factory-reset your Deck.

## In Gaming Mode: public IP check

Press **Run network test** in the panel. Record IPv4/IPv6 and compare against your ordinary connection. With VPN and guard off, a successful test saves an in-memory baseline for this panel; a subsequent test can compare detected addresses. IP geolocation is approximate, and an address change does not establish a leak-free tunnel. The direct IPv4 probe uses a numeric HTTPS address, so DNS failure alone cannot make that test falsely succeed as a block. With guard active and VPN manually disconnected, all probes must be blocked/unavailable. Reconnect and verify VPN IP returns. A failed request could also mean the service or connection is unavailable, so repeat across events; this is not a comprehensive IP or DNS leak audit. Do not use sensitive traffic during tests.

## Live testing checklist (important)

1. With guard OFF and VPN disconnected, record your ordinary IPv4 and IPv6 if present (e.g. `curl -4 https://api.ipify.org` and `curl -6 https://api6.ipify.org`). Make sure no sensitive application is active during tests.
2. Connect VPN and enable guard. Record that IPv4 differs from ordinary IP. IPv6 may show a VPN IP or be blocked; it must not show your ordinary IPv6. Run `sudo nft list table inet deck_vpn_guard` and check `policy drop` on both chains. Run `sudo systemctl status deck-vpn-guard.service` and ensure it is active. The UI's "RULES ACTIVE" is not a leak-test result.
3. Keep the following test running in a Desktop terminal (Ctrl+C to stop), then disconnect from the plugin while guard remains enabled. All requests must fail, not show your real IP. Reconnect and verify only VPN IP appears. Test server changes and toggling Wi-Fi/dock Ethernet while watching this loop. This does not test DNS by itself.
   ```bash
   while true; do
     printf '%s IPv4: ' "$(date +%T)"; curl -4 -sS --max-time 2 https://api.ipify.org || printf 'BLOCKED'; echo
     printf 'IPv6: '; curl -6 -sS --max-time 2 https://api6.ipify.org || printf 'BLOCKED'; echo
     sleep 1
   done
   ```
4. With guard active and VPN disconnected, test a numeric-IP destination (if reachable before): `curl --max-time 3 https://1.1.1.1/cdn-cgi/trace`. It must fail. If `dig` is available, `dig @1.1.1.1 example.org +time=1 +tries=1` and `dig +tcp @1.1.1.1 example.org +time=1 +tries=1` must both fail. Repeat for IPv6 if available. Use a DNS leak test while connected if desired. DHCP and neighbor discovery are deliberately allowed; all normal public DNS queries outside VPN should be blocked.
5. Reboot with guard AND auto-connect enabled only after steps 1–4 pass and offline recovery is available. Test reconnect after reboot, sleep/resume, Wi-Fi/dock changes, and forced VPN client termination during a local-only test. Testing the earliest boot gap requires an external packet capture and is not guaranteed by a post-boot curl. If anything shows the ordinary IP, or the VPN cannot reconnect, disable guard via recovery and do not rely on this build. Never test using sensitive traffic.

## Upgrade an installed earlier helper

Leave the firewall OFF, turn auto-connect OFF, and disconnect the VPN from the panel first. From the repository directory (or extracted source ZIP) run:

```bash
sudo bash upgrade.sh
```

This replaces the backend only; existing login and stored settings are unchanged. Install the matching 0.2.2 ZIP through Decky afterward to obtain the new IP-check panel. Restarting may briefly interrupt networking. Confirm the VPN IP, then run the live guard tests before enabling boot protection. If the upgrade fails, run the recovery script above.

## Build and tests

`npm ci --ignore-scripts && npm run check && npm run build`
`python3 -m unittest discover -s tests -v`
`node --check dist/index.js`
`bash -n setup.sh recovery.sh upgrade.sh`

Run `python3 build.py` to generate the installable ZIP from the checked-in source and compiled frontend.

Unit tests exercise firewall rule generation, atomic apply, failure paths, preference persistence, disconnect without unlocking, location validation, CLI background connection arguments and independent daemon status reporting. They use mocked subprocesses and **do not** prove the kernel network filtering is correct. The included compiled JS is generated using the official Decky preset. No third-party VPN binary is in this ZIP.

## License

This repository retains its GPL-3.0 license. Original MIT-licensed application code and the MIT-licensed reference contribution retain their notices in `LICENSE-MIT` and `LICENSE-template`. See `THIRD_PARTY_NOTICES.md` for the Decky API's LGPL notice and AdGuard CLI's separate terms. The proprietary AdGuard executable and all credentials are excluded.

Frontend smoke tests (mocked Decky API): `node --test tests/test_ui.mjs`.
