# Deck VPN Guard Desktop 0.1.2

A native Tkinter controller matching the Gaming Mode panel. It uses the existing Deck VPN Guard service and shares its connection, server choice, firewall and auto-connect preferences. The desktop app does not create another tunnel or system service.
0.1.1 launches the system Python interpreter through Polkit, keeping the helper directory private.

## Install on your Steam Deck

With the existing 0.2.0+ backend installed and working, extract the desktop ZIP. Open Konsole in this directory and run:

```bash
bash install.sh
```

The installer copies the UI into your normal user application directory and places one root-owned, restricted IPC helper in the existing VPN helper directory. It does not change networking, the firewall, the original helper, or the CLI account profile.

Open **Deck VPN Guard** from the KDE application menu. Authenticate once per app session using the KDE/Polkit authorization prompt. All UI widgets run as your normal user. The authenticated helper accepts only the existing VPN controls and exits when the input pipe closes. Closing the window hides it in the KDE tray if available. The tray icon shows actual connection state and its tooltip shows kill-switch status. Click the tray icon to reopen, or use Quit to close the app and authorization bridge without disconnecting the VPN. If KDE does not expose a system tray, closing quits the app normally. No autostart or new daemon is installed.

The network check uses ipify, Cloudflare and IPLeak only when you press Run network test. Approximate IPv4 exit metadata and comparison against a non-VPN baseline are displayed; the comparison is not proof of leak-free traffic. Run the independent DNS/WebRTC check in your default browser if desired.

## Remove only the desktop app

Close the app, extract this package if necessary, and run `bash uninstall.sh`. The Gaming Mode plugin, VPN profile, system service, boot dependency, and active settings remain untouched.

## Tests

`python3 -m unittest discover -s desktop -p 'test_*.py' -v`

The protocol and diagnostic tests are mocked. Test the actual KDE authorization prompt and UI on hardware; the desktop package has not been live-tested on SteamOS.

## Update from Desktop 0.1.1

Quit the old app (not just minimize it), extract the new ZIP, and run `bash update.sh` as your normal user. This changes only the desktop-side files, does not ask for sudo, and leaves the existing authenticated helper and VPN daemon alone. KDE's session D-Bus tray watcher and the installed PyGObject/Gio bindings are used for the tray icon. If unavailable, the window still works normally.
