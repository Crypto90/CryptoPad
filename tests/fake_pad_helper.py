#!/usr/bin/env python3
"""A stand-in for controltogether-pad (ControlTogether's docs/pad-helper.md, protocol 1), with
made-up consoles and no network at all.

For CryptoPad's tests and for trying the panel (CRYPTOPAD_PAD_HELPER=tests/fake_pad_helper.py). Its
consoles have documentation addresses (192.0.2.x, TEST-NET-1), so nothing on a real network is ever
asked. ``FAKE_PAD_DIR`` is a folder for what it was asked (calls.jsonl) and what it remembers (the
consoles woken); ``FAKE_PAD_PROTOCOL`` changes what --version says.

What it does on purpose, to try CryptoPad's side:
- PS5-Living-Room (ready), PS4-Bedroom (standby until woken), PS5-Office (state unknown, asks for
  the login passcode 1234). PIN 12345678.
- ControlTogether game computers (the planned interface): Steam-Machine (ready), GAMING-PC (busy:
  pairs, but play ends with "busy") and Studio-Mac (only the app open: refuses pairing). The PIN its
  screen "shows" is 87654321; wake --target gc wants its --mac addresses.
- While playing: Cross gives rumble, Circle haptics (with --dualsense), Triangle the light bar,
  Options the console's vibration setting "weak"; PS with Create ends the session as the console
  would (quit and error console_disconnected, exit 1).
"""

import argparse
import base64
import binascii
import json
import os
import sys
import time

CONSOLES = [
    {"host": "192.0.2.10", "name": "PS5-Living-Room", "target": "ps5", "id": "A1B2C3D4E5F6", "state": "ready"},
    {"host": "192.0.2.11", "name": "PS4-Bedroom", "target": "ps4", "id": "0A0B0C0D0E0F", "state": "standby"},
    {"host": "192.0.2.12", "name": "PS5-Office", "target": "ps5", "id": "AABBCCDDEEFF", "state": "unknown",
     "passcode": "1234"},
]
PIN = "12345678"
GAME_COMPUTERS = [
    {"host": "192.0.2.30", "port": 9310, "name": "Steam-Machine", "kind": "steammachine", "system": "steamos",
     "id": "7f3a9c01", "version": "0.9.9", "state": "ready", "wake": ["AA:BB:CC:DD:EE:01"]},
    {"host": "192.0.2.31", "port": 9310, "name": "GAMING-PC", "kind": "pc", "system": "windows", "id": "55aa1002",
     "version": "0.9.9", "state": "busy", "busy_with": "a ControlTogether session", "wake": ["aa:bb:cc:dd:ee:02"]},
    {"host": "192.0.2.32", "port": 9310, "name": "Studio-Mac", "kind": "mac", "system": "macos", "id": "0c0ffe03",
     "version": "0.9.9", "state": "app_only"},
]
GC_PIN = "87654321"
GC_KEYS = {"app_id": "a1" * 16, "pair_key": "5e" * 32}
# regist_key: the registration key's text ("c45a5e2f"), then zeros, as the real one prints it
KEYS = {"regist_key": "63343561356532660000000000000000", "rp_key": "00112233445566778899aabbccddeeff", "rp_key_type": 2}
FOLDER = os.environ.get("FAKE_PAD_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".fake-pad")
RANGES = {"buttons": (0, 0xFFFF), "l2": (0, 255), "r2": (0, 255), "lx": (-32768, 32767), "ly": (-32768, 32767),
          "rx": (-32768, 32767), "ry": (-32768, 32767)}


def out(obj):
    print(json.dumps(obj), flush=True)


def fail(code, message, status=1):
    out({"event": "error", "code": code, "message": message})
    sys.exit(status)


def note(kind, **data):
    os.makedirs(FOLDER, exist_ok=True)
    with open(os.path.join(FOLDER, "calls.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": kind, "argv": sys.argv[1:], **data}) + "\n")


def awake(c):
    return c["state"] != "standby" or os.path.exists(os.path.join(FOLDER, "awake-" + c["host"]))


def console(host, target=None):
    c = next((c for c in CONSOLES if c["host"] == host), None)
    if not c:
        fail("session_request_failed", f"No console answers at {host}.")
    if target and c["target"] != target:
        fail("version_mismatch", f"{host} is a {c['target'].upper()}: check --target.")
    return c


def secret(*needed):
    line = sys.stdin.readline()
    try:
        value = json.loads(line)
    except ValueError:
        fail("bad_input", "The first line on stdin is not JSON.", 2)
    if not isinstance(value, dict) or any(k not in value for k in needed):
        fail("bad_input", "The first line on stdin lacks a key.", 2)
    return value


def account_ok(text):
    try:
        raw = base64.urlsafe_b64decode(str(text).replace("+", "-").replace("/", "_") + "=" * (-len(str(text)) % 4))
    except (binascii.Error, ValueError):
        return False
    return len(raw) == 8


def play(a, c):
    keys = secret("regist_key", "rp_key")
    if keys.get("regist_key") != KEYS["regist_key"] or keys.get("rp_key") != KEYS["rp_key"]:
        out({"event": "quit", "reason": "ctrl_refused", "text": "The console refused this computer: link it again."})
        fail("ctrl_refused", "The console refused this computer: link it again.")
    note("play", dualsense=a.dualsense, retry=a.retry_seconds)
    out({"event": "connecting"})
    until = time.monotonic() + a.retry_seconds
    while not awake(c):  # a console still waking up refuses the first connections
        if time.monotonic() > until:
            text = "The console did not answer: check its address, rest mode and Remote Play."
            out({"event": "quit", "reason": "session_request_failed", "text": text})
            fail("session_request_failed", text)
        time.sleep(0.05)
    out({"event": "nickname", "nickname": c["name"]})
    waiting_for_pin = bool(c.get("passcode"))
    if waiting_for_pin:
        out({"event": "login_pin_request", "incorrect": False})
    else:
        out({"event": "connected"})
    state = dict.fromkeys(RANGES, 0)
    last_warning = 0.0
    for line in sys.stdin:
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict):
                raise ValueError
        except ValueError:
            if time.monotonic() - last_warning > 1:
                last_warning = time.monotonic()
                out({"event": "warning", "code": "bad_input", "message": "A line on stdin was not JSON."})
            continue
        if "login_pin" in msg:
            note("login_pin", length=len(str(msg["login_pin"])))
            if not waiting_for_pin:
                continue
            if str(msg["login_pin"]) == c["passcode"]:
                waiting_for_pin = False
                out({"event": "connected"})
            else:
                out({"event": "login_pin_request", "incorrect": True})
            continue
        if msg.get("cmd") == "stop":
            out({"event": "quit", "reason": "stopped", "text": "The session was stopped."})
            return 0
        if msg.get("cmd") == "standby":
            out({"event": "quit", "reason": "console_shutdown", "text": "The console went to rest mode."})
            return 0
        before = dict(state)
        for k, (lo, hi) in RANGES.items():  # a key a line leaves out keeps its value; out of range is clamped
            if k in msg:
                state[k] = max(lo, min(hi, int(msg[k])))
        note("state", state=dict(state), line=msg)
        pressed = lambda bit: bool(state["buttons"] & bit) and not before["buttons"] & bit  # noqa: E731
        released = lambda bit: not state["buttons"] & bit and bool(before["buttons"] & bit)  # noqa: E731
        if pressed(1):
            out({"event": "rumble", "left": 200, "right": 100})
        if released(1):
            out({"event": "rumble", "left": 0, "right": 0})
        if pressed(2) and a.dualsense:
            out({"event": "haptics", "left": 120, "right": 60})
        if pressed(8):
            out({"event": "led", "r": 255, "g": 0, "b": 64})
        if pressed(4096):
            out({"event": "haptic_intensity", "level": "weak"})
        if state["buttons"] & 32768 and state["buttons"] & 8192:
            text = "The console ended the session."
            out({"event": "quit", "reason": "console_disconnected", "text": text, "detail": "fake: PS + Create"})
            fail("console_disconnected", text)
    out({"event": "quit", "reason": "stopped", "text": "The session was stopped."})  # stdin ended
    return 0


def game_computer(a):
    """pair, and wake and play with --target gc."""
    if not a.host:
        fail("bad_arguments", "--host is needed.", 2)
    g = next((g for g in GAME_COMPUTERS if g["host"] == a.host), None)
    if not g:
        fail("unreachable", f"No game computer answers at {a.host}.")
    if a.command == "pair":
        if g["state"] == "app_only":
            fail("refused", "Only the ControlTogether app is open there; its service is not running.")
        out({"event": "pin_shown"})
        line = sys.stdin.readline()
        if not line:
            fail("cancelled", "No PIN came.")
        try:
            pin = str(json.loads(line).get("pin"))
        except (ValueError, AttributeError):
            fail("bad_input", "The PIN line is not JSON.", 2)
        note("pair", length=len(pin))
        if pin != GC_PIN:
            fail("wrong_pin", "The PIN is not the one on the screen.")
        out({"event": "paired", "id": g["id"], "name": g["name"], **GC_KEYS})
        return 0
    if a.command == "wake":
        if not a.mac or any(m.lower() not in [w.lower() for w in g.get("wake", [])] for m in a.mac):
            fail("bad_arguments", "--mac is not this computer's.", 2)
        open(os.path.join(FOLDER, "awake-" + g["host"]), "w").close()
        out({"event": "woken"})
        return 0
    if a.command == "play":
        keys = secret("id", "app_id", "pair_key")
        if keys["id"] != g["id"] or keys["app_id"] != GC_KEYS["app_id"] or keys["pair_key"] != GC_KEYS["pair_key"]:
            out({"event": "quit", "reason": "refused", "text": "The game computer does not know this pairing: pair again."})
            fail("refused", "The game computer does not know this pairing: pair again.")
        note("play", dualsense=a.dualsense, retry=a.retry_seconds, port=a.port)
        out({"event": "connecting"})
        if g["state"] == "busy":
            out({"event": "busy", "busy_with": g["busy_with"]})
            text = f"{g['name']} is busy with {g['busy_with']}."
            out({"event": "quit", "reason": "busy", "text": text})
            fail("busy", text)
        out({"event": "connected"})
        for line in sys.stdin:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("cmd") == "stop":
                out({"event": "quit", "reason": "stopped", "text": "The session was stopped."})
                return 0
            note("state", state=msg)
            if msg.get("buttons", 0) & 1:
                out({"event": "rumble", "left": 90, "right": 30})
        out({"event": "quit", "reason": "stopped", "text": "The session was stopped."})
        return 0
    fail("bad_arguments", f"{a.command} is not for a game computer.", 2)


def main():
    if sys.argv[1:] == ["--version"]:
        out({"event": "version", "version": "0.0-fake", "protocol": int(os.environ.get("FAKE_PAD_PROTOCOL", "1")),
             "openssl": "none"})
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["discover", "register", "wake", "play", "pair"])
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--mac", action="append", default=[])
    ap.add_argument("--target", choices=["ps5", "ps4", "gc"])
    ap.add_argument("--timeout-ms", type=int, default=2000)
    ap.add_argument("--retry-seconds", type=int, default=20)
    ap.add_argument("--dualsense", action="store_true")
    try:
        a = ap.parse_args()
    except SystemExit:
        fail("bad_arguments", "The command line is wrong.", 2)
    note("start")
    if a.command == "discover":
        for c in CONSOLES:
            if a.host and c["host"] != a.host:
                continue
            state = "ready" if c["state"] == "standby" and awake(c) else c["state"]
            out({"event": "console", "host": c["host"], "name": c["name"], "target": c["target"], "state": state,
                 "id": c["id"], "system_version": "fake"})
        for g in GAME_COMPUTERS:
            if a.host and g["host"] != a.host:
                continue
            out({"event": "game_computer", **{k: v for k, v in g.items()}})
        out({"event": "done"})
        return 0
    if a.command == "pair" or a.target == "gc":
        return game_computer(a)
    if not a.host or not a.target:
        fail("bad_arguments", "--host and --target are needed.", 2)
    c = console(a.host, a.target)
    if a.command == "register":
        s = secret("pin", "account_id")
        note("register", got=sorted(s))
        if str(s["pin"]) != PIN or not account_ok(s["account_id"]):
            fail("register_failed", "The console did not register this computer.")
        out({"event": "registered", "host": c["host"], "target": c["target"], "nickname": c["name"],
             "server_mac": c["id"].lower(), **KEYS})
    elif a.command == "wake":
        s = secret("regist_key")
        if s["regist_key"] != KEYS["regist_key"]:
            fail("wake_failed", "Not linked to this console.")
        open(os.path.join(FOLDER, "awake-" + c["host"]), "w").close()
        out({"event": "woken"})
    elif a.command == "play":
        return play(a, c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
