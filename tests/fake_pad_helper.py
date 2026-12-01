#!/usr/bin/env python3
"""A stand-in for controltogether-pad: its interface, with two made-up consoles and no network at all.

For CryptoPad's tests and for trying the panel (CRYPTOPAD_PAD_HELPER=tests/fake_pad_helper.py). Its
consoles have documentation addresses (192.0.2.x, TEST-NET-1), so nothing on a real network is
ever asked. ``FAKE_PAD_DIR`` is a folder for what it was asked (calls.jsonl) and what it remembers
(the console woken).
"""

import argparse
import json
import os
import sys
import time

CONSOLES = [
    {"host": "192.0.2.10", "name": "PS5-Living-Room", "target": "ps5", "id": "A1:B2:C3:D4:E5:F6"},
    {"host": "192.0.2.11", "name": "PS4-Bedroom", "target": "ps4", "id": "0a0b0c0d0e0f"},
]
PIN = "12345678"
KEYS = {"regist_key": "6b657931", "rp_key": "00112233445566778899aabbccddeeff", "rp_key_type": 2}
FOLDER = os.environ.get("FAKE_PAD_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".fake-pad")


def out(obj):
    print(json.dumps(obj), flush=True)


def fail(code, message):
    out({"event": "error", "code": code, "message": message})
    sys.exit(2)


def note(kind, **data):
    os.makedirs(FOLDER, exist_ok=True)
    with open(os.path.join(FOLDER, "calls.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": kind, "argv": sys.argv[1:], **data}) + "\n")


def awake(host):
    return os.path.exists(os.path.join(FOLDER, "awake-" + host))


def console(host, target=None):
    c = next((c for c in CONSOLES if c["host"] == host), None)
    if not c:
        fail("unreachable", f"No console answers at {host}.")
    if target and c["target"] != target:
        fail("wrong_target", f"{host} is a {c['target'].upper()}.")
    return c


def secret():
    line = sys.stdin.readline()
    try:
        value = json.loads(line)
    except ValueError:
        fail("bad_input", "The first input line must be JSON.")
    if not isinstance(value, dict):
        fail("bad_input", "The first input line must be a JSON object.")
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["discover", "register", "wake", "play"])
    ap.add_argument("--host")
    ap.add_argument("--target", choices=["ps5", "ps4"])
    ap.add_argument("--timeout-ms", type=int, default=2000)
    ap.add_argument("--dualsense", action="store_true")
    a = ap.parse_args()
    note("start")
    if a.command == "discover":
        for c in CONSOLES:
            if a.host and c["host"] != a.host:
                continue
            state = "ready" if c["target"] == "ps5" or awake(c["host"]) else "standby"
            out({"event": "console", "host": c["host"], "name": c["name"], "target": c["target"], "state": state, "id": c["id"]})
        out({"event": "done"})
        return
    c = console(a.host, a.target)
    if a.command == "register":
        s = secret()
        note("register", got=sorted(s))
        if s.get("pin") != PIN:
            fail("wrong_pin", "The console did not take this PIN. Enter the one it shows now.")
        if not s.get("account_id"):
            fail("no_account", "No account ID.")
        out({"event": "registered", "host": c["host"], "target": c["target"], "nickname": c["name"],
             "server_mac": c["id"].replace(":", "").lower(), **KEYS})
    elif a.command == "wake":
        s = secret()
        if s.get("regist_key") != KEYS["regist_key"]:
            fail("wrong_key", "Not linked to this console.")
        open(os.path.join(FOLDER, "awake-" + c["host"]), "w").close()
        out({"event": "woken"})
    elif a.command == "play":
        s = secret()
        if any(s.get(k) != KEYS[k] for k in ("regist_key", "rp_key", "rp_key_type")):
            fail("wrong_key", "Not linked to this console.")
        if c["target"] == "ps4" and not awake(c["host"]):
            fail("asleep", "The console is in rest mode.")
        note("play", dualsense=a.dualsense)
        out({"event": "connecting"})
        time.sleep(0.05)
        out({"event": "connected"})
        rumbling = False
        for line in sys.stdin:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("cmd") == "stop":
                out({"event": "quit", "reason": "stopped", "text": ""})
                return
            note("state", state=msg)
            pressed = bool(msg.get("buttons", 0) & 1)
            if pressed != rumbling:
                rumbling = pressed
                out({"event": "rumble", "left": 200 if pressed else 0, "right": 100 if pressed else 0})
            if msg.get("buttons", 0) & (1 << 15) and msg.get("buttons", 0) & (1 << 13):
                out({"event": "quit", "reason": "console", "text": "The console went to rest mode."})
                sys.exit(0)


if __name__ == "__main__":
    main()
