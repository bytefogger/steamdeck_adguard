# Deck VPN Guard

AdGuard VPN integration for Steam Deck, providing Gaming Mode and Desktop Mode controls through a shared system service.

## Features

- VPN connection and server selection
- Persistent IPv4 and IPv6 firewall kill switch
- Automatic connection at startup and reconnection
- Connection status and public IP diagnostics
- External IP, DNS and WebRTC leak testing
- Desktop application with system tray integration

## Requirements

- Steam Deck running SteamOS
- Decky Loader for Gaming Mode integration
- AdGuard VPN account
- Administrator access (sudo)

## Installation

### 1. Download

Download the installation package from [Releases](https://github.com/bytefogger/steamdeck_adguard/releases).

Download the official AdGuard VPN CLI x86-64 archive from the [AdGuard release page](https://github.com/AdguardTeam/AdGuardVPNCLI/releases/tag/v1.9.4).

### 2. Install the backend

Extract the Deck VPN Guard ZIP and open Konsole in Desktop Mode.

```bash
cd ~/Downloads/deck-vpn-guard

sudo bash setup.sh --check-only

sudo bash setup.sh "$HOME/Downloads/adguardvpn-cli-1.9.4-linux-x86_64.tar.gz"
```

Adjust the paths to match your download location.

The installer verifies the AdGuard CLI signature, installs the system service and configures its startup dependency. The kill switch and automatic connection are disabled by default.

### 3. Authenticate

```bash
sudo env HOME=/home/.deck-vpn-guard \
  AGVPN_CLI_DATA_PATH=/home/.deck-vpn-guard/profile \
  XDG_DATA_HOME=/home/.deck-vpn-guard \
  /home/.deck-vpn-guard/adguardvpn-cli login
```

Complete authentication using your AdGuard account.

### 4. Gaming Mode

1. Open Decky Loader.
2. Enable Developer Mode in Settings.
3. Select **Install Plugin from ZIP File**.
4. Select the Deck VPN Guard release ZIP.

### 5. Desktop Mode (optional)

Download and extract the desktop companion package from Releases.

Open Konsole in the extracted directory and run:

```bash
bash install.sh
```

Launch **Deck VPN Guard** from the application menu. Both interfaces use the same backend, VPN account and persistent settings.

## Architecture

Deck VPN Guard uses the official AdGuard VPN CLI for VPN connectivity.

A dedicated systemd service manages the connection lifecycle, persistent configuration and firewall rules. Gaming Mode and Desktop Mode communicate with this service through a local Unix socket.

The kill switch uses an independent nftables table with default-drop IPv4 and IPv6 filtering. When enabled, ordinary network traffic is permitted through the VPN tunnel only, with restricted exceptions for VPN transport and essential network configuration.

A NetworkManager drop-in ensures firewall initialization precedes normal network startup. Existing system service definitions and firewall rules are not overwritten.

## Recovery

To disable the firewall guard and restore normal networking, run:

```bash
sudo /home/.deck-vpn-guard/recovery.sh
```

This removes the NetworkManager dependency, disables the service and removes its dedicated firewall table while preserving the AdGuard account profile.

## Build from source

Requires Node.js, npm and Python 3.

```bash
npm ci --ignore-scripts
python3 build.py
```

The build process compiles the Decky frontend, executes automated tests and generates the installation package.

## Security

The AdGuard VPN CLI is authenticated using its digital signature and a pinned signing-key fingerprint. Proprietary AdGuard binaries and account credentials are not distributed with this project.

Network diagnostics are initiated manually and use external IP-check services.

Automated tests do not establish leak-free operation on physical hardware. Validate the kill switch during disconnection, reconnection, sleep and startup before relying on it. See the [testing guide](docs/installation-and-testing.md#live-testing-checklist-important).

## License

GPL-3.0. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md).

Independent project, not affiliated with AdGuard, Valve or Decky Loader.