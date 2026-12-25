#!/usr/bin/env python3
"""Build, test and package the installable Decky ZIP."""
from pathlib import Path
import json
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
FILES = [
    "main.py", "plugin.json", "package.json", "package-lock.json",
    "rollup.config.js", "tsconfig.json", "README.md", "CHANGELOG.md",
    "LICENSE", "LICENSE-MIT", "LICENSE-template", "LICENSE-decky-api",
    "THIRD_PARTY_NOTICES.md", "setup.sh", "recovery.sh", "upgrade.sh",
    "src/index.tsx", "src/globals.d.ts", "dist/index.js", "dist/index.js.map",
    "service/guard.py", "service/deck-vpn-guard.service",
    "service/deck-vpn-guard-network.conf", "service/adguard.gpg",
    "tests/test_guard.py", "tests/test_ip.py", "tests/test_ui.mjs",
    "docs/installation-and-testing.md", "build.py", ".gitignore",
]

def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)

def main():
    run("npm", "run", "check")
    run("npm", "run", "build")
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")
    run("node", "--test", "tests/test_ui.mjs")
    run("node", "--check", "dist/index.js")
    run("bash", "-n", "setup.sh")
    run("bash", "-n", "upgrade.sh")
    run("bash", "-n", "recovery.sh")
    version = json.loads((ROOT / "package.json").read_text())["version"]
    out = ROOT / f"deck-vpn-guard-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in FILES:
            archive.write(ROOT / name, "deck-vpn-guard/" + name)
    with zipfile.ZipFile(out) as archive:
        assert archive.testzip() is None
        for name in FILES:
            assert archive.read("deck-vpn-guard/" + name) == (ROOT / name).read_bytes()
    print(out)

if __name__ == "__main__":
    main()
