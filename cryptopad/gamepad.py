"""Reading the controller: SDL's game controller mapping, in a process of its own.

SDL (through pygame-ce) knows the button layout of nearly every controller: a DualSense, a DualShock
4, an Xbox controller, a Switch Pro controller and hundreds of others all come out the same way, by
the place of each button. The rare device SDL has no mapping for is read as a plain joystick.

It runs in its own process because SDL wants its event loop on a main thread (macOS above all),
and the main thread belongs to the window. It sends the state of the controller in use whenever it
changes, as the rest of CryptoPad (and ControlTogether) speaks of it::

    {"connected", "name", "kind", "buttons", "l2", "r2", "lx", "ly", "rx", "ry", "devices"}

``buttons`` is a bit mask (BITS), the triggers 0..255, the sticks -32768..32767, ``kind`` the
controller's family (1 DualSense, 2 Xbox, 3 another, 4 DualShock 4: ControlTogether's numbers).
"""

from __future__ import annotations

import math
import os
import time

BITS = {
    "cross": 1 << 0, "circle": 1 << 1, "square": 1 << 2, "triangle": 1 << 3,
    "left": 1 << 4, "right": 1 << 5, "up": 1 << 6, "down": 1 << 7,
    "l1": 1 << 8, "r1": 1 << 9, "l3": 1 << 10, "r3": 1 << 11,
    "options": 1 << 12, "share": 1 << 13, "touchpad": 1 << 14, "home": 1 << 15,
}

KIND_DUALSENSE, KIND_XBOX, KIND_OTHER, KIND_DUALSHOCK = 1, 2, 3, 4

#: SDL_GameControllerButton: its number -> our name (SDL 2.0.14 and newer).
SDL_BUTTONS = {
    0: "cross", 1: "circle", 2: "square", 3: "triangle", 4: "share", 5: "home", 6: "options",
    7: "l3", 8: "r3", 9: "l1", 10: "r1", 11: "up", 12: "down", 13: "left", 14: "right", 20: "touchpad",
}

IDLE = {"connected": False, "name": "", "kind": 0, "buttons": 0, "l2": 0, "r2": 0,
        "lx": 0, "ly": 0, "rx": 0, "ry": 0}


def kind_of(name: str) -> int:
    """The controller's family by its name, as SDL reports it."""
    n = (name or "").lower()
    if "dualsense" in n or "ps5" in n:
        return KIND_DUALSENSE
    if "dualshock" in n or "ps4" in n or "ps3" in n:
        return KIND_DUALSHOCK
    if "xbox" in n or "xinput" in n or "x-box" in n:
        return KIND_XBOX
    return KIND_OTHER


def _axis(v) -> int:
    return max(-32768, min(32767, int(v)))


def _trigger(v) -> int:
    """SDL's trigger 0..32767 as 0..255."""
    return max(0, min(255, round(max(0, int(v)) * 255 / 32767)))


def read_controller(c) -> dict:
    """The state of an SDL game controller (pygame._sdl2.controller.Controller)."""
    buttons = 0
    for number, name in SDL_BUTTONS.items():
        try:
            if c.get_button(number):
                buttons |= BITS[name]
        except Exception:  # noqa: BLE001 - an older SDL without this button
            pass
    return {"buttons": buttons, "l2": _trigger(c.get_axis(4)), "r2": _trigger(c.get_axis(5)),
            "lx": _axis(c.get_axis(0)), "ly": _axis(c.get_axis(1)),
            "rx": _axis(c.get_axis(2)), "ry": _axis(c.get_axis(3))}


def read_joystick(j, kind: int) -> dict:
    """A joystick SDL has no mapping for, by the common layouts (CryptoPad 0.2's tables, simplified)."""
    nb, na, nh = j.get_numbuttons(), j.get_numaxes(), j.get_numhats()
    b = [j.get_button(i) for i in range(nb)]
    a = [j.get_axis(i) for i in range(na)]
    on = lambda i: i < nb and bool(b[i])  # noqa: E731
    if kind in (KIND_DUALSENSE, KIND_DUALSHOCK) and nb >= 14:
        order = {"square": 0, "cross": 1, "circle": 2, "triangle": 3, "l1": 4, "r1": 5,
                 "share": 8, "options": 9, "l3": 10, "r3": 11, "home": 12, "touchpad": 13}
    else:
        order = {"cross": 0, "circle": 1, "square": 2, "triangle": 3, "l1": 4, "r1": 5,
                 "share": 6, "options": 7, "l3": 8, "r3": 9, "home": 10}
    buttons = 0
    for name, i in order.items():
        if on(i):
            buttons |= BITS[name]
    if nh:
        hx, hy = j.get_hat(0)
        buttons |= (BITS["up"] if hy == 1 else 0) | (BITS["down"] if hy == -1 else 0)
        buttons |= (BITS["left"] if hx == -1 else 0) | (BITS["right"] if hx == 1 else 0)
    stick = lambda i: _axis((a[i] if i < na else 0.0) * 32767)  # noqa: E731
    trig = lambda i: max(0, min(255, round(((a[i] + 1) / 2) * 255))) if i < na else 0  # noqa: E731
    return {"buttons": buttons, "l2": trig(4), "r2": trig(5),
            "lx": stick(0), "ly": stick(1), "rx": stick(2), "ry": stick(3)}


def demo_state(t: float) -> dict:
    """A controller that plays by itself, for setting up a scene without one in hand."""
    step = int(t * 2.5) % 20
    names = ["cross", "circle", "square", "triangle", "up", "right", "down", "left", "l1", "r1",
             "share", "options", "touchpad", "home", "l3", "r3", "cross", "triangle", "l1", "r1"]
    buttons = BITS[names[step]]
    angle = t * 2.2
    pull = (math.sin(t * 1.7) + 1) / 2
    return {"connected": True, "name": "Demo", "kind": 0, "buttons": buttons,
            "l2": round(255 * pull), "r2": round(255 * (1 - pull)),
            "lx": round(32767 * math.cos(angle)), "ly": round(32767 * math.sin(angle)),
            "rx": round(32767 * math.sin(angle * 0.7)), "ry": round(32767 * math.cos(angle * 1.3))}


def strengths(values) -> tuple:
    """Remote Play's motors, 0..255 each (low frequency, high frequency), as SDL's 0..1."""
    try:
        low, high = (max(0, min(255, int(v))) / 255 for v in values)
        return low, high
    except (TypeError, ValueError):
        return 0.0, 0.0


def rumble(device, motors: tuple, ms: int) -> None:
    """The console's rumble on the controller in use (Remote Play)."""
    if not device:
        return
    target = device.get("pad") or device.get("joystick")
    try:
        if any(motors):
            target.rumble(motors[0], motors[1], ms)
        else:
            target.stop_rumble()
    except Exception:  # noqa: BLE001 - a controller without motors, or an older SDL
        pass


def light(device, rgb) -> None:
    """The light bar colour the game on the console wants (a DualSense's or DualShock 4's)."""
    if not device:
        return
    target = device.get("pad") or device.get("joystick")
    try:
        target.set_led(tuple(max(0, min(255, int(v))) for v in rgb))
    except Exception:  # noqa: BLE001 - no light bar
        pass


def run(out_q, cmd_q, stop) -> None:
    """The input process: polls the controllers about 250 times a second until `stop` is set."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
    os.environ["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"] = "0"  # by place: the bottom button is cross
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    try:
        import pygame
        from pygame._sdl2 import controller as sdl_controller
        pygame.init()
        pygame.joystick.init()
        sdl_controller.init()
    except Exception as e:  # noqa: BLE001
        out_q.put({**IDLE, "error": f"The controller library could not start: {e}", "devices": []})
        return

    devices = {}  # instance id -> {"name", "kind", "pad", "joystick"}
    chosen = None
    current = None
    held = (0.0, 0.0)  # the console's rumble while playing on it, renewed before SDL ends it
    renew = 0.0
    last = None
    last_sent = 0.0

    def scan():
        devices.clear()
        for index in range(pygame.joystick.get_count()):
            try:
                joystick = pygame.joystick.Joystick(index)
                joystick.init()
                pad = sdl_controller.Controller(index) if sdl_controller.is_controller(index) else None
                name = (pad.name if pad else None) or joystick.get_name() or "Controller"
                devices[joystick.get_instance_id()] = {"name": name, "kind": kind_of(name), "pad": pad,
                                                       "joystick": joystick}
            except Exception:  # noqa: BLE001 - a device that went away meanwhile
                continue

    scan()
    while not stop.is_set():
        while not cmd_q.empty():
            try:
                cmd = cmd_q.get_nowait()
            except Exception:  # noqa: BLE001
                break
            if isinstance(cmd, dict) and "choose" in cmd:
                chosen = cmd["choose"]
                last = None
            if isinstance(cmd, dict) and "rumble" in cmd:
                if cmd.get("hold", True):
                    held = strengths(cmd["rumble"])
                    rumble(devices.get(current), held, 5000)
                    renew = time.monotonic() + 4.0
                else:  # a haptics pulse (about 100 ms), then the held rumble again
                    rumble(devices.get(current), strengths(cmd["rumble"]), 120)
                    renew = time.monotonic() + 0.12
            if isinstance(cmd, dict) and "led" in cmd:
                light(devices.get(current), cmd["led"])
        if any(held) and time.monotonic() >= renew:
            rumble(devices.get(current), held, 5000)  # the console's rumble stays until it sends another
            renew = time.monotonic() + 4.0
        rescan = False
        for event in pygame.event.get():
            if event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                rescan = True
        if rescan:
            scan()
            last = None
        ids = list(devices)
        use = chosen if chosen in devices else (ids[0] if ids else None)
        current = use
        if use is None:
            state = dict(IDLE)
        else:
            d = devices[use]
            try:
                values = read_controller(d["pad"]) if d["pad"] else read_joystick(d["joystick"], d["kind"])
                state = {"connected": True, "name": d["name"], "kind": d["kind"], **values}
            except Exception:  # noqa: BLE001
                scan()
                continue
        state["device"] = use
        state["devices"] = [{"id": i, "name": devices[i]["name"]} for i in ids]
        now = time.monotonic()
        moved = state != last
        news = last is None or state["connected"] != last["connected"] or state["devices"] != last["devices"]
        # At most 120 states a second (a moving stick changes every poll), at once when news; once a second anyway
        if (moved and (news or now - last_sent >= 1 / 120)) or now - last_sent > 1.0:
            out_q.put(state)
            last = state
            last_sent = now
        time.sleep(0.004)
