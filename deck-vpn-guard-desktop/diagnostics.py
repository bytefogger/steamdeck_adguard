"""Public network checks run as the desktop user, never as the VPN service."""
import concurrent.futures
import ipaddress
import json
import os
import subprocess
import time

EXTERNAL_URL = "https://ipleak.net/"
ENDPOINTS = {
    "ipv4": (4, "https://api.ipify.org"),
    "ipv6": (6, "https://api6.ipify.org"),
    "direct": (4, "https://1.1.1.1/cdn-cgi/trace"),
    "details": (4, "https://ipv4.ipleak.net/json/"),
}

def parse_ip(text, version):
    try:
        ip = ipaddress.ip_address(text.strip())
        return str(ip) if ip.version == version else None
    except (ValueError, AttributeError):
        return None

def parse_details(text):
    try:
        value = json.loads(text)
        if not isinstance(value, dict) or not isinstance(value.get("ip"), str):
            return None
        ip = parse_ip(value["ip"], 4)
        if not ip:
            return None
        result = {"ip": ip}
        for key, name in (("country_name", "country"), ("city_name", "city"), ("isp_name", "isp")):
            if isinstance(value.get(key), str):
                result[name] = "".join(c for c in value[key] if c.isprintable())[:100]
        if type(value.get("as_number")) is int and 0 < value["as_number"] < 2**32:
            result["asn"] = value["as_number"]
        return result
    except (ValueError, TypeError):
        return None

def probe(key):
    version, url = ENDPOINTS[key]
    try:
        result = subprocess.run(
            ["/usr/bin/curl", f"-{version}", "--silent", "--show-error", "--fail",
             "--noproxy", "*", "--proto", "=https", "--connect-timeout", "4",
             "--max-time", "7", "--max-filesize", "32768", url],
            env={"PATH": "/usr/bin:/bin", "HOME": os.path.expanduser("~"), "LANG": "C", "LC_ALL": "C"},
            stdin=subprocess.DEVNULL, capture_output=True, timeout=9, check=False,
        )
        if result.returncode:
            return None
        text = result.stdout.decode("utf-8", "replace")
        if key == "details":
            return parse_details(text)
        if key == "direct":
            text = next((line[3:] for line in text.splitlines() if line.startswith("ip=")), "")
        return parse_ip(text, version)
    except (OSError, subprocess.TimeoutExpired):
        return None

def addresses(result):
    return {value for value in (result.get("ipv4"), result.get("ipv6"), result.get("direct"),
                                (result.get("details") or {}).get("ip")) if value}

def same_network(before, after):
    return all(before.get(key) == after.get(key) for key in
               ("status", "location", "wanted", "armed", "lock", "selected"))

def summarize(result, before, after, baseline=None):
    if not same_network(before, after):
        return ("Network changed during the test. Recheck.", "warn")
    found = addresses(result)
    if before.get("armed") and before.get("status") == "disconnected" and not before.get("wanted"):
        return ("Traffic detected with VPN disconnected. Do not rely on the kill switch.", "bad") if found else (
            "All four probes unavailable in this check. Repeat on reconnect.", "good")
    if before.get("status") == "connected":
        if not found:
            return ("VPN connected; no public IP reachable.", "bad")
        if baseline:
            original = addresses(baseline)
            if original & found:
                return ("A public IP matches your non-VPN baseline. Possible leak.", "bad")
            if any((":" in old) == (":" in new) for old in original for new in found):
                return ("Public IP differs from recorded baseline. Not a full leak audit.", "good")
        return ("Public internet reachable. Compare against a non-VPN baseline.", "info")
    if before.get("status") == "disconnected" and not any(before.get(k) for k in ("wanted", "lock", "armed")) and found:
        return ("Baseline saved for this session. Connect VPN and test again.", "good")
    return ("Public internet reachable." if found else "No public IP reachable.", "info")

def run_test():
    if os.geteuid() == 0:
        raise RuntimeError("Desktop network checks must run without root privileges.")
    with open("/proc/self/cgroup") as f:
        if "deck-vpn-guard.service" in f.read():
            raise RuntimeError("Network checks cannot run inside the VPN service.")
    started = time.monotonic()
    keys = list(ENDPOINTS)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        result = dict(zip(keys, pool.map(probe, keys)))
    result["elapsed"] = time.monotonic() - started
    return result
