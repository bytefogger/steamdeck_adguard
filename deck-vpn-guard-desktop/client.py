"""Unprivileged client for the authenticated session bridge."""
import json
import os
import select
import subprocess
import threading
import time

PATH = "/home/.deck-vpn-guard/desktop-bridge.py"

class Bridge:
    def __init__(self):
        self.proc = None
        self.closed = False
        self.lock = threading.Lock()
    @property
    def alive(self):
        return self.proc is not None and self.proc.poll() is None
    def _read(self, timeout=100):
        p = self.proc
        end = time.monotonic() + timeout
        data = bytearray()
        while time.monotonic() < end:
            remaining = end - time.monotonic()
            if not select.select([p.stdout], [], [], max(0, remaining))[0]:
                break
            block = os.read(p.stdout.fileno(), 4096)
            if not block:
                raise RuntimeError("Authentication cancelled or service unavailable.")
            data.extend(block)
            if len(data) > 256 * 1024:
                raise RuntimeError("Invalid response.")
            if data.endswith(b"\n"):
                return json.loads(data)
        raise RuntimeError("Request timed out.")
    def open(self):
        with self.lock:
            if self.closed:
                raise RuntimeError("App closed.")
            if self.alive:
                return
            self.proc = subprocess.Popen(
                ["/usr/bin/pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", PATH],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, bufsize=0,
            )
            try:
                if self._read(120).get("ready") is not True:
                    raise RuntimeError("Could not unlock controls.")
            except Exception:
                self._close_pipe()
                raise
    def call(self, op, arg=None):
        with self.lock:
            if self.closed or not self.alive:
                raise RuntimeError("Unlock desktop controls first.")
            self.proc.stdin.write((json.dumps({"op": op, "arg": arg}) + "\n").encode())
            self.proc.stdin.flush()
            result = self._read()
            if not result.get("ok"):
                raise RuntimeError(result.get("error", "Request failed."))
            return result["result"]
    def _close_pipe(self):
        if self.proc is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
    def close(self):
        self.closed = True
        self._close_pipe()
