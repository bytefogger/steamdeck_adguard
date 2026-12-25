#!/usr/bin/python3 -I
"""Session-only authenticated bridge to the existing root-owned service."""
import json
import os
import socket
import sys

SOCKET = "/run/deck-vpn-guard/control.sock"
MAX_REQUEST = 4096
MAX_RESPONSE = 256 * 1024

def validate(data):
    if not isinstance(data, dict) or set(data) - {"op", "arg"}:
        raise ValueError("Invalid request")
    op, arg = data.get("op"), data.get("arg")
    if op in ("state", "locations", "connect", "disconnect"):
        if arg is not None:
            raise ValueError("Unexpected argument")
    elif op in ("auto", "lock"):
        if type(arg) is not bool:
            raise ValueError("Expected boolean")
    elif op == "select":
        if not isinstance(arg, str) or len(arg) > 80 or any(ord(c) < 32 for c in arg) or arg.startswith("-"):
            raise ValueError("Invalid location")
    else:
        raise ValueError("Unsupported operation")
    return {"op": op, "arg": arg}

def rpc(data):
    request = validate(data)
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(95)
        s.connect(SOCKET)
        s.sendall((json.dumps(request) + "\n").encode())
        with s.makefile("rb") as stream:
            raw = stream.readline(MAX_RESPONSE + 1)
        if not raw or len(raw) > MAX_RESPONSE or not raw.endswith(b"\n"):
            raise RuntimeError("Invalid service response")
        result = json.loads(raw)
        if not isinstance(result, dict) or type(result.get("ok")) is not bool:
            raise RuntimeError("Invalid service response")
        return result

def serve(inp, out, handler=rpc):
    out.write('{"ready":true}\n')
    out.flush()
    while True:
        raw = inp.readline(MAX_REQUEST + 1)
        if not raw:
            break
        if len(raw) > MAX_REQUEST or not raw.endswith("\n"):
            break
        try:
            result = handler(json.loads(raw))
        except (ValueError, TypeError, OSError, RuntimeError) as exc:
            result = {"ok": False, "error": str(exc)[:180]}
        out.write(json.dumps(result) + "\n")
        out.flush()

if __name__ == "__main__":
    if os.geteuid() != 0:
        sys.exit("Authentication required.")
    try:
        serve(sys.stdin, sys.stdout)
    except BrokenPipeError:
        pass
