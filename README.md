# Deck VPN Guard

A Decky plugin for controlling AdGuard VPN on Steam Deck, with a persistent optional firewall kill switch.

## Features
- Connect, disconnect and select a VPN server from Gaming Mode.
- Automatically load available locations and show actual connection status.
- Auto-connect on boot and retry while a connection is requested.
- Independent IPv4/IPv6 firewall guard that remains enabled when the VPN disconnects.
- On-demand public-IP tests, approximate exit country/city, network provider and ASN, baseline comparison, and an external IP/DNS/WebRTC test link.

Requires an AdGuard VPN account. The proprietary AdGuard Linux CLI is downloaded separately from AdGuard and verified against its signing key. It is not redistributed here.

## Install

Download the installable ZIP from [Releases](https://github.com/bytefogger/steamdeck_adguard/releases). The source ZIP generated automatically by GitHub is **not** a Decky installation package.

First-time setup installs a local systemd service and a NetworkManager startup dependency, then requires authentication of the separate AdGuard CLI profile. Read the [installation and recovery guide](docs/installation-and-testing.md) before running the installer.

If the 0.2.0 system backend is already installed, install the 0.2.2 ZIP directly through Decky Developer Mode. Do not rerun the system installer.

## Recovery

If networking is blocked, run this from a local Desktop Mode terminal:

```bash
sudo /home/.deck-vpn-guard/recovery.sh
```

This disables the local guard service, removes its NetworkManager dependency and firewall table, and restores normal networking without deleting the AdGuard account profile.

## Build from source

Node.js, npm and Python 3 are required.

```bash
npm ci --ignore-scripts
python3 build.py
```

The build script type-checks and compiles the frontend, runs the mocked Python and UI tests, validates the shell scripts, and packages an installable ZIP. Generated files and dependencies are excluded from Git. The installable ZIP is the release asset.

## Security and privacy

No automatic public-IP diagnostics: the Run network test button queries ipify, Cloudflare and IPLeak using the ordinary Deck user. The separate VPN service manages the local firewall. Automated tests do not establish leak-free behavior on real hardware; validate the network and recovery procedure on your Deck before relying on the kill switch. See the [live testing checklist](docs/installation-and-testing.md#live-testing-checklist-important).

## License

GPL-3.0. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md). Independent project; not affiliated with AdGuard, Valve or Decky.
