"""Reading the controller: SDL's game controller mapping, in a process of its own.

SDL (through pygame-ce) knows the button layout of nearly every controller: a DualSense, a DualShock
4, an Xbox controller, a Switch Pro controller and hundreds of others all come out the same way, by
the place of each button; the community's list (data/gamecontrollerdb.txt) adds a few thousand more.
A controller you mapped yourself (Map buttons, in the panel's Setup) is read by your map; the rare
device nobody knows is read as a plain joystick, its buttons guessed.

It runs in its own process because SDL wants its event loop on a main thread (macOS above all),
and the main thread belongs to the window. It sends the state of the controller in use whenever it
changes, as the rest of CryptoPad (and ControlTogether) speaks of it::

    {"connected", "name", "kind", "buttons", "l2", "r2", "lx", "ly", "rx", "ry", "device", "devices"}

``buttons`` is a bit mask (BITS), the triggers 0..255, the sticks -32768..32767, ``kind`` the
controller's family (1 DualSense, 2 Xbox, 3 another, 4 DualShock 4: ControlTogether's numbers).
With no controller chosen, the one in use is shown: the one whose button was pressed last.

Besides the state it sends events: ``{"event": "captured", ...}`` when the control the Map buttons
asked for was heard, ``{"event": "raw", ...}`` the joystick's numbers while the panel looks at them.
"""

from __future__ import annotations

import math
import os
import re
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


# ------------------------------------------------------------------ your own buttons (Map buttons)

TRIGGERS = ("l2", "r2")
STICKS = ("lx", "ly", "rx", "ry")
CONTROLS = tuple(BITS) + TRIGGERS + STICKS

#: A control's place on a raw joystick, written as SDL writes it in its mappings: ``b3`` button 3,
#: ``h0.1`` hat 0 pushed up (2 right, 4 down, 8 left), ``a2`` all of axis 2 (``a2~`` turned round),
#: ``+a2`` / ``-a2`` half of it.
BINDING = re.compile(r"b(\d{1,3})|h(\d{1,2})\.(1|2|4|8)|([+-]?)a(\d{1,3})(~?)")


def parse_binding(text):
    """("b", n), ("h", n, direction) or ("a", n, "+"/"-"/"", turned round); None if it is none."""
    m = BINDING.fullmatch(text) if isinstance(text, str) else None
    if not m:
        return None
    if m.group(1) is not None:
        return ("b", int(m.group(1)))
    if m.group(2) is not None:
        return ("h", int(m.group(2)), int(m.group(3)))
    if m.group(4) and m.group(6):
        return None  # half an axis turned round: SDL knows it, the Map buttons never makes it
    return ("a", int(m.group(5)), m.group(4), bool(m.group(6)))


def clean_map(value) -> dict:
    """{control: binding} with only the controls and bindings there are; a stick only on a whole axis."""
    out = {}
    if isinstance(value, dict):
        for control in CONTROLS:
            b = parse_binding(value.get(control))
            if b is None or (control in STICKS and (b[0] != "a" or b[2])):
                continue
            out[control] = value[control]
    return out


def compile_map(value) -> list:
    """A map ready for reading: [(control, parsed binding)]."""
    return [(control, parse_binding(text)) for control, text in clean_map(value).items()]


def _hat_mask(x: int, y: int) -> int:
    return (1 if y == 1 else 0) | (2 if x == 1 else 0) | (4 if y == -1 else 0) | (8 if x == -1 else 0)


def _level(j, b) -> float:
    """How far a binding is pressed, 0..1 (a button or a hat's direction: 0 or 1)."""
    try:
        if b[0] == "b":
            return 1.0 if j.get_button(b[1]) else 0.0
        if b[0] == "h":
            return 1.0 if _hat_mask(*j.get_hat(b[1])) & b[2] else 0.0
        v = j.get_axis(b[1])
    except Exception:  # noqa: BLE001 - pygame.error: a button or axis this joystick doesn't have
        return 0.0
    if b[2] == "+":
        return max(0.0, min(1.0, v))
    if b[2] == "-":
        return max(0.0, min(1.0, -v))
    return max(0.0, min(1.0, ((-v if b[3] else v) + 1) / 2))


def read_mapped(j, compiled: list) -> dict:
    """A joystick read by your own buttons (compile_map); what you skipped stays at rest."""
    out = {"buttons": 0, "l2": 0, "r2": 0, "lx": 0, "ly": 0, "rx": 0, "ry": 0}
    for control, b in compiled:
        if control in BITS:
            if _level(j, b) > 0.5:
                out["buttons"] |= BITS[control]
        elif control in TRIGGERS:
            out[control] = round(_level(j, b) * 255)
        else:  # a stick: a whole axis
            try:
                v = j.get_axis(b[1])
            except Exception:  # noqa: BLE001
                v = 0.0
            out[control] = _axis((-v if b[3] else v) * 32767)
    return out


def raw_of(j) -> dict:
    """Everything a joystick reports, by number: what the Map buttons listens to and Setup shows."""
    nb, na, nh = j.get_numbuttons(), j.get_numaxes(), j.get_numhats()
    return {"b": [i for i in range(nb) if j.get_button(i)],
            "a": [round(float(j.get_axis(i)), 3) for i in range(na)],
            "h": [list(j.get_hat(i)) for i in range(nh)]}


REST, MOVED = 0.35, 0.6  # how far from rest an axis is let go of, and pressed


class Capture:
    """Listens on a raw joystick for the one control the Map buttons asks for.

    ``rest`` is the joystick untouched (raw_of, when the mapping started: a trigger resting at -1 is
    at rest there). First everything has to be back at rest (the last control let go), then the first
    control that moves far from rest is the answer, as a binding. ``want``:

    - "button": a button, a hat's direction or an axis pushed (some controllers' d-pads are axes);
    - "trigger": its axis if it has one; a click first waits a moment for an axis behind it;
    - "stick": an axis only, the direction asked for (right, down) counting as plus.
    """

    WAIT_FOR_AXIS = 0.5
    SETTLE = 2.0  # an axis away from its rest this long, nothing else pressed: it rests there

    def __init__(self, rest: dict, want: str):
        self.rest, self.want = rest, want
        self.ready = False
        self.started = None
        self.click = None
        self.since = 0.0

    def _axis_binding(self, i: int, rest: float, v: float) -> str:
        if self.want == "stick":
            return f"a{i}" if v > rest else f"a{i}~"
        if rest < -0.5:
            return f"a{i}"  # resting at one end: a trigger
        if rest > 0.5:
            return f"a{i}~"
        return f"+a{i}" if v > rest else f"-a{i}"

    def moved(self, raw: dict, far: float) -> list:
        """What is away from rest by more than `far`: [(binding, "b"/"h"/"a")], the farthest axis first."""
        out = [(f"b{i}", "b") for i in raw.get("b", []) if i not in self.rest.get("b", [])]
        rest_h = self.rest.get("h", [])
        for i, (x, y) in enumerate(raw.get("h", [])):
            if [x, y] != list(rest_h[i] if i < len(rest_h) else [0, 0]):
                d = 1 if y == 1 else 4 if y == -1 else 2 if x == 1 else 8 if x == -1 else 0
                if d:
                    out.append((f"h{i}.{d}", "h"))
        rest_a = self.rest.get("a", [])
        axes = []
        for i, v in enumerate(raw.get("a", [])):
            r = rest_a[i] if i < len(rest_a) else 0.0
            if abs(v - r) > far:
                axes.append((abs(v - r), i, r, v))
        axes.sort(key=lambda a: -a[0])
        return out + [(self._axis_binding(i, r, v), "a") for _, i, r, v in axes]

    def feed(self, raw: dict, now: float):
        """The binding once it is heard, else None."""
        if not self.ready:
            self.started = now if self.started is None else self.started
            away = self.moved(raw, REST)
            if away and now - self.started >= self.SETTLE and all(kind == "a" for _, kind in away):
                # Some controllers report a trigger at 0 until it first moves, then at -1 where it rests
                self.rest = {**self.rest, "a": list(raw.get("a", []))}
                away = []
            self.ready = not away
            return None
        found = self.moved(raw, MOVED)
        axes = [text for text, kind in found if kind == "a"]
        if self.want == "stick":
            return axes[0] if axes else None
        if self.want == "trigger":
            if axes:
                return axes[0]
            if found and self.click is None:
                self.click, self.since = found[0][0], now
            if self.click is not None and (not found or now - self.since >= self.WAIT_FOR_AXIS):
                return self.click  # a click with no axis behind it (let go, or held long enough)
            return None
        return found[0][0] if found else None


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


def how_read(device: dict, maps: dict) -> str:
    """"own" (your Map buttons), "sdl" (SDL's or the community's layout) or "guess" (nobody knows it)."""
    if device.get("guid") in maps:
        return "own"
    return "sdl" if device.get("pad") else "guess"


def pick(devices: dict, chosen, mapping, active, maps: dict):
    """The controller shown: the one being mapped, else the one chosen, else the one in use (pressed
    last), else the first one with a known layout, else the first."""
    for wanted in (mapping, chosen, active):
        if wanted is not None and wanted in devices:
            return wanted
    known = [i for i, d in devices.items() if how_read(d, maps) != "guess"]
    return known[0] if known else next(iter(devices), None)


def controller_db() -> str:
    """The community's controller list bundled with CryptoPad (SDL_GameControllerDB, zlib licence)."""
    from . import paths
    return os.path.join(paths.resource_dir(), "data", "gamecontrollerdb.txt")


def run(out_q, cmd_q, stop) -> None:
    """The input process: polls the controllers about 250 times a second until `stop` is set."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
    os.environ["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"] = "0"  # by place: the bottom button is cross
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    if os.path.isfile(controller_db()):
        os.environ.setdefault("SDL_GAMECONTROLLERCONFIG_FILE", controller_db())  # read once, when SDL starts
    try:
        import pygame
        from pygame._sdl2 import controller as sdl_controller
        pygame.init()
        pygame.joystick.init()
        sdl_controller.init()
    except Exception as e:  # noqa: BLE001
        out_q.put({**IDLE, "error": f"The controller library could not start: {e}", "devices": []})
        return

    devices = {}  # instance id -> {"name", "kind", "guid", "counts", "pad", "joystick"}
    maps = {}  # guid -> compile_map(): your own buttons, from the settings
    chosen = None  # picked in the panel; None: the one in use
    active = None  # the one whose button was pressed last
    axis_from = {}  # (instance id, axis) -> its first value: an axis far from it is in use
    mapping = None  # the Map buttons: {"device", "rest", "capture"}
    raw_until = 0.0  # the panel looks at the raw numbers until then (it renews this every few seconds)
    raw_last, raw_sent = None, 0.0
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
                devices[joystick.get_instance_id()] = {
                    "name": name, "kind": kind_of(name), "guid": joystick.get_guid(), "pad": pad, "joystick": joystick,
                    "counts": [joystick.get_numbuttons(), joystick.get_numaxes(), joystick.get_numhats()]}
            except Exception:  # noqa: BLE001 - a device that went away meanwhile
                continue

    def command(cmd, now):
        nonlocal chosen, last, held, renew, maps, mapping, raw_until
        if not isinstance(cmd, dict):
            return
        if "choose" in cmd:
            chosen = cmd["choose"]
            last = None
        if "maps" in cmd and isinstance(cmd["maps"], dict):
            maps = {guid: compile_map(m) for guid, m in cmd["maps"].items()}
            last = None
        if "map_start" in cmd:
            target = cmd["map_start"] if cmd["map_start"] in devices else current
            mapping = None
            if target in devices:
                mapping = {"device": target, "rest": raw_of(devices[target]["joystick"]), "capture": None}
            out_q.put({"event": "mapping", "device": target if mapping else None})
        if "capture" in cmd and mapping:
            mapping["capture"] = Capture(mapping["rest"], str(cmd["capture"]))
        if cmd.get("map_end"):
            mapping = None
        if "raw" in cmd:
            raw_until = now + 6.0 if cmd["raw"] else 0.0
        if "rumble" in cmd:
            if cmd.get("hold", True):
                held = strengths(cmd["rumble"])
                rumble(devices.get(current), held, 5000)
                renew = now + 4.0
            else:  # a haptics pulse (about 100 ms), then the held rumble again
                rumble(devices.get(current), strengths(cmd["rumble"]), 120)
                renew = now + 0.12
        if "led" in cmd:
            light(devices.get(current), cmd["led"])

    scan()
    while not stop.is_set():
        now = time.monotonic()
        while not cmd_q.empty():
            try:
                cmd = cmd_q.get_nowait()
            except Exception:  # noqa: BLE001
                break
            command(cmd, now)
        if any(held) and now >= renew:
            rumble(devices.get(current), held, 5000)  # the console's rumble stays until it sends another
            renew = now + 4.0
        rescan = False
        for event in pygame.event.get():
            if event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                rescan = True
            elif event.type == pygame.JOYBUTTONDOWN:
                active = getattr(event, "instance_id", active)
            elif event.type == pygame.JOYHATMOTION and tuple(getattr(event, "value", (0, 0))) != (0, 0):
                active = getattr(event, "instance_id", active)
            elif event.type == pygame.JOYAXISMOTION:
                key = (getattr(event, "instance_id", None), getattr(event, "axis", None))
                if abs(event.value - axis_from.setdefault(key, event.value)) > MOVED:
                    active = key[0]
        if rescan:
            scan()
            last = None
            if mapping and mapping["device"] not in devices:
                mapping = None
                out_q.put({"event": "mapping", "device": None})
        use = pick(devices, chosen, mapping and mapping["device"], active, maps)
        current = use
        if use is None:
            state = dict(IDLE)
        else:
            d = devices[use]
            try:
                if d["guid"] in maps:
                    values = read_mapped(d["joystick"], maps[d["guid"]])
                elif d["pad"]:
                    values = read_controller(d["pad"])
                else:
                    values = read_joystick(d["joystick"], d["kind"])
                state = {"connected": True, "name": d["name"], "kind": d["kind"], **values}
                if mapping and mapping["capture"] and mapping["device"] == use:
                    heard = mapping["capture"].feed(raw_of(d["joystick"]), now)
                    if heard:
                        mapping["rest"] = mapping["capture"].rest  # where its axes rest, if that was learnt
                        mapping["capture"] = None
                        out_q.put({"event": "captured", "device": use, "binding": heard})
                if now < raw_until:
                    raw = raw_of(d["joystick"])
                    if (raw != raw_last and now - raw_sent >= 1 / 30) or now - raw_sent > 1.0:
                        out_q.put({"event": "raw", "device": use, "guid": d["guid"], "raw": raw})
                        raw_last, raw_sent = raw, now
            except Exception:  # noqa: BLE001
                scan()
                continue
        state["device"] = use
        state["chosen"] = chosen if chosen in devices else None
        state["devices"] = [{"id": i, "name": d["name"], "guid": d["guid"], "how": how_read(d, maps),
                             "counts": d["counts"]} for i, d in devices.items()]
        moved = state != last
        news = (last is None or state["connected"] != last["connected"] or state["devices"] != last["devices"]
                or state["device"] != last["device"] or state["chosen"] != last["chosen"])
        # At most 120 states a second (a moving stick changes every poll), at once when news; once a second anyway
        if (moved and (news or now - last_sent >= 1 / 120)) or now - last_sent > 1.0:
            out_q.put(state)
            last = state
            last_sent = now
        time.sleep(0.004)
