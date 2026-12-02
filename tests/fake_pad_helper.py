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
- ControlTogether game computers: Steam-Machine (ready, playing Celeste, wakes over the network),
  GAMING-PC (port 9500, busy with "Alex on MacBook" until taken over), Studio-Mac (only the app
  open) and Desk-PC (no screen for the PIN, somebody has to choose what to share, no controller
  plugged in). The PIN is 87654321; 00000000 has run out; three wrong tries are too many.
- FAKE_PAD_SCREEN_OFF=1: play on a game computer ends with cannot_share (its TV is off).
  FAKE_PAD_FILTERED=1: discover hears nothing and warns local_network, as on a Mac without access.
- While playing: Cross gives rumble, Circle haptics (with --dualsense), Triangle the light bar,
  Options the console's vibration setting "weak"; PS with Create ends the session as the console
  would (quit and error console_disconnected, exit 1).
"""

import argparse
import base64
import binascii
import json
import os
import re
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
    {"host": "192.0.2.30", "port": 9413, "name": "Steam-Machine", "kind": "steammachine", "system": "linux",
     "id": "7f3a9c01" * 4, "version": "0.9.9", "state": "ready", "game": "Celeste", "wake": ["aa:bb:cc:dd:ee:01"]},
    {"host": "192.0.2.31", "port": 9500, "name": "GAMING-PC", "kind": "tower", "system": "windows", "id": "55aa1002" * 4,
     "version": "0.9.9", "state": "busy", "busy_with": "Alex on MacBook", "wake": []},
    {"host": "192.0.2.32", "port": 9413, "name": "Studio-Mac", "kind": "macstudio", "system": "macos", "id": "0c0ffe03" * 4,
     "version": "0.9.9", "state": "app_only", "wake": []},
    {"host": "192.0.2.33", "port": 9413, "name": "Desk-PC", "kind": "minipc", "system": "linux", "id": "d35c0004" * 4,
     "version": "0.9.9", "state": "ready", "wake": [], "choice": True, "no_pads": "Linux without access to uinput"},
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


def tries(g, add=0):
    path = os.path.join(FOLDER, "pin-tries-" + g["host"])
    n = int(open(path).read()) if os.path.exists(path) else 0
    if add:
        n += add
        with open(path, "w") as f:
            f.write(str(n))
    return n


def game_computer(a):
    """pair, and wake and play with --target gc, as docs/pad-helper.md says (protocol 1)."""
    if not a.host:
        fail("bad_arguments", "--host is needed.", 2)
    g = next((g for g in GAME_COMPUTERS if g["host"] == a.host and (a.port or 9413) == g["port"]), None)
    if a.command == "wake":
        if not a.mac:
            fail("bad_arguments", "--mac is needed.", 2)
        note("wake_gc", macs=a.mac)
        if g:
            open(os.path.join(FOLDER, "awake-" + g["host"]), "w").close()
        out({"event": "woken", "packets": 3 * len(a.mac)})
        return 0
    if not g:
        fail("no_answer", "No game computer answers at that address.")
    if a.command == "pair":
        if a.app_id is not None and not re.fullmatch(r"[0-9a-f]{32}", a.app_id):
            fail("bad_arguments", '"--app-id" has to be 32 hex digits.', 2)
        note("pair_start", app_id=a.app_id)
        if g["state"] == "app_only":
            fail("app_only", "Only the ControlTogether app is open there.")
        if tries(g) >= 3:
            fail("too_many_tries", "The PIN was typed wrong too often.")
        out({"event": "pin_shown", "name": g["name"], "on_screen": g["kind"] != "minipc", "seconds": 300})
        line = sys.stdin.readline()
        try:
            msg = json.loads(line) if line else {"cmd": "stop"}
        except ValueError:
            fail("bad_input", "The line is not JSON.", 2)
        if msg.get("cmd") == "stop":
            fail("cancelled", "Stopped instead of a PIN.")
        pin = re.sub(r"\s", "", str(msg.get("pin")))
        note("pair", length=len(pin))
        if not re.fullmatch(r"\d{8}", pin):
            fail("bad_input", "The PIN has to be 8 digits.", 2)
        if pin == "00000000":
            fail("pin_expired", "No PIN is up any more.")
        if pin != GC_PIN:
            tries(g, 1)
            fail("wrong_pin", "Not the PIN it shows.")
        out({"event": "paired", "host": g["host"], "port": g["port"], "id": g["id"], "name": g["name"], "kind": g["kind"],
             "app_id": a.app_id or GC_KEYS["app_id"], "pair_key": GC_KEYS["pair_key"]})
        return 0
    if a.command == "play":
        out({"event": "connecting"})
        keys = secret("app_id", "pair_key")
        if keys.get("id") not in (None, g["id"]) or keys["pair_key"] != GC_KEYS["pair_key"]:
            out({"event": "quit", "reason": "not_paired", "text": "It does not know this computer: pair again."})
            fail("not_paired", "It does not know this computer: pair again.")
        note("play", dualsense=a.dualsense, retry=a.retry_seconds, port=a.port, target="gc")
        out({"event": "waiting", "for": "choice" if g.get("choice") else "picture"})
        if os.environ.get("FAKE_PAD_SCREEN_OFF"):
            text = "The game computer's screen sharing did not start: its screen is off."
            out({"event": "quit", "reason": "cannot_share", "text": text, "detail": "The system's screen sharing said no."})
            fail("cannot_share", text)
        if g["state"] == "busy":
            out({"event": "busy", "busy_with": g["busy_with"]})
            line = sys.stdin.readline()
            msg = json.loads(line) if line.strip() else {"cmd": "stop"}
            if msg.get("cmd") != "take_over":
                out({"event": "quit", "reason": "stopped", "text": "The session was stopped."})
                return 0
            note("take_over")
        pads = {"pads": 0, "pads_problem": g["no_pads"]} if g.get("no_pads") else {"pads": 1}
        out({"event": "connected", "name": g["name"], "kind": g["kind"], **pads, **({"game": g["game"]} if g.get("game") else {})})
        for line in sys.stdin:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("cmd") == "stop":
                out({"event": "quit", "reason": "stopped", "text": "The session was stopped."})
                return 0
            if msg.get("cmd") == "standby" or "login_pin" in msg:
                out({"event": "warning", "code": "unsupported", "message": "Nothing for a game computer."})
                continue
            note("state", state=msg)
            if msg.get("buttons", 0) & 1:
                out({"event": "rumble", "left": 90, "right": 30})
            if msg.get("buttons", 0) & (1 << 15) and msg.get("buttons", 0) & (1 << 13):
                out({"event": "quit", "reason": "gc_stopped", "text": "The game computer went to sleep."})
                return 0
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
    ap.add_argument("--app-id")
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
        if os.environ.get("FAKE_PAD_FILTERED"):
            out({"event": "warning", "code": "local_network",
                 "message": "Nothing answered: macOS may not let this app see the local network."})
            out({"event": "done"})
            return 0
        for c in CONSOLES:
            if a.host and c["host"] != a.host:
                continue
            state = "ready" if c["state"] == "standby" and awake(c) else c["state"]
            out({"event": "console", "host": c["host"], "name": c["name"], "target": c["target"], "state": state,
                 "id": c["id"], "system_version": "fake"})
        for g in GAME_COMPUTERS:
            if a.host and g["host"] != a.host:
                continue
            out({"event": "game_computer", **{k: v for k, v in g.items() if k not in ("choice", "no_pads")}})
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
