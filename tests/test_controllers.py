"""Controllers SDL doesn't know: your own buttons (Map buttons), listening for a control, the one in use."""

import os
import queue

import pytest

from cryptopad import gamepad
from cryptopad.gamepad import BITS, Capture, clean_map, compile_map, parse_binding, pick, raw_of, read_mapped
from cryptopad.server import Core, create_app
from cryptopad.settings import Settings, clean_pad_maps
from cryptopad.skins import Skins

from .helpers import KeyPair

GUID = "03000000373500003c10000000000000"  # a GameSir pad SDL has no layout for (Tarantula 8K)


class Joy:
    """A raw joystick: buttons pressed, axes -1..1, hats (x, y)."""

    def __init__(self, nb=16, axes=(0.0, 0.0, 0.0, 0.0, -1.0, -1.0), hats=((0, 0),)):
        self.nb = nb
        self.pressed = set()
        self.axes = list(axes)
        self.hats = [tuple(h) for h in hats]

    def get_numbuttons(self):
        return self.nb

    def get_numaxes(self):
        return len(self.axes)

    def get_numhats(self):
        return len(self.hats)

    def get_button(self, i):
        if i >= self.nb:
            raise RuntimeError("Invalid joystick button")
        return 1 if i in self.pressed else 0

    def get_axis(self, i):
        if i >= len(self.axes):
            raise RuntimeError("Invalid joystick axis")
        return self.axes[i]

    def get_hat(self, i):
        return self.hats[i]


def test_bindings_are_written_as_sdl_writes_them():
    assert parse_binding("b3") == ("b", 3)
    assert parse_binding("h0.4") == ("h", 0, 4)
    assert parse_binding("a2") == ("a", 2, "", False)
    assert parse_binding("a2~") == ("a", 2, "", True)
    assert parse_binding("-a5") == ("a", 5, "-", False)
    for bad in ("", "b", "h0.3", "x1", "+a2~", "b1;", None, 3, "b1234"):
        assert parse_binding(bad) is None


def test_a_map_keeps_only_what_there_is():
    m = clean_map({"cross": "b0", "lx": "a0", "ly": "+a1", "rx": "b4", "l2": "a4", "jump": "b9", "up": "h0.1",
                   "circle": "nonsense"})
    assert m == {"cross": "b0", "up": "h0.1", "l2": "a4", "lx": "a0"}  # a stick only on a whole axis
    assert clean_map("b0") == {} and clean_map(None) == {}


def test_read_by_your_own_buttons():
    j = Joy()
    m = compile_map({"cross": "b1", "circle": "b2", "up": "h0.1", "left": "-a6", "l2": "a4", "r2": "b7",
                     "lx": "a0", "ly": "a1~", "home": "b40"})
    j.axes += [0.0]  # axis 6: a d-pad as an axis
    j.pressed = {1, 7}
    j.hats = [(0, 1)]
    j.axes[0], j.axes[1], j.axes[4], j.axes[6] = 0.5, 1.0, 0.0, -1.0
    s = read_mapped(j, m)
    assert s["buttons"] == BITS["cross"] | BITS["up"] | BITS["left"]  # b40 isn't there: not pressed, no error
    assert s["l2"] == 128 and s["r2"] == 255  # a trigger half pulled from -1; a trigger that is a button
    assert s["lx"] == 16383 and s["ly"] == -32767
    assert read_mapped(j, [])["buttons"] == 0


def test_listening_waits_for_rest_first():
    j = Joy()
    rest = raw_of(j)
    j.pressed = {5}  # still holding the last button when the step starts
    c = Capture(rest, "button")
    assert c.feed(raw_of(j), 0.0) is None
    assert c.feed(raw_of(j), 0.1) is None
    j.pressed = set()
    assert c.feed(raw_of(j), 0.2) is None  # let go: now it listens
    j.pressed = {9}
    assert c.feed(raw_of(j), 0.3) == "b9"


def test_listening_for_buttons_d_pads_and_axes():
    j = Joy(axes=(0.0, 0.0, 0.0, 0.0, -1.0, -1.0, 0.0))
    rest = raw_of(j)
    c = Capture(rest, "button")
    c.feed(raw_of(j), 0)
    j.hats = [(-1, 0)]
    assert c.feed(raw_of(j), 1) == "h0.8"
    j.hats = [(0, 0)]
    c = Capture(rest, "button")
    c.feed(raw_of(j), 0)
    j.axes[6] = 1.0  # a d-pad as an axis
    assert c.feed(raw_of(j), 1) == "+a6"
    j.axes[6] = 0.0
    c = Capture(rest, "button")
    c.feed(raw_of(j), 0)
    j.axes[1] = 0.3  # a stick nudged a little: nothing yet
    assert c.feed(raw_of(j), 1) is None


def test_a_rest_that_was_wrong_is_learnt():
    j = Joy(axes=(0.0, 0.0, 0.0, 0.0, 0.0, -1.0))
    rest = raw_of(j)  # this pad said 0 for its trigger before it first moved
    j.axes[4] = -1.0  # where it really rests
    c = Capture(rest, "button")
    assert c.feed(raw_of(j), 0.0) is None
    assert c.feed(raw_of(j), 1.0) is None and not c.ready
    assert c.feed(raw_of(j), Capture.SETTLE) is None and c.ready
    j.pressed = {3}
    assert c.feed(raw_of(j), 2.5) == "b3"
    assert c.rest["a"][4] == -1.0
    # A button still held is never taken for the rest
    j.pressed = {3}
    c = Capture(rest, "button")
    c.feed(raw_of(j), 0.0)
    assert c.feed(raw_of(j), 5.0) is None and not c.ready


def test_a_trigger_prefers_its_axis():
    j = Joy()
    rest = raw_of(j)
    # A click first (some pads have a button behind the trigger), then the axis: the axis it is
    c = Capture(rest, "trigger")
    c.feed(raw_of(j), 0)
    j.pressed = {6}
    assert c.feed(raw_of(j), 1.0) is None
    j.axes[4] = 0.9
    assert c.feed(raw_of(j), 1.1) == "a4"  # resting at -1: the whole axis
    # Only a click: after a moment, or once let go
    j.pressed, j.axes[4] = set(), -1.0
    c = Capture(rest, "trigger")
    c.feed(raw_of(j), 0)
    j.pressed = {7}
    assert c.feed(raw_of(j), 1.0) is None
    assert c.feed(raw_of(j), 1.0 + Capture.WAIT_FOR_AXIS) == "b7"
    j.pressed = set()
    c = Capture(rest, "trigger")
    c.feed(raw_of(j), 0)
    j.pressed = {7}
    c.feed(raw_of(j), 1.0)
    j.pressed = set()
    assert c.feed(raw_of(j), 1.1) == "b7"
    # Both triggers on one axis (old Xbox drivers): each a half
    j = Joy(axes=(0.0, 0.0, 0.0))
    rest = raw_of(j)
    c = Capture(rest, "trigger")
    c.feed(raw_of(j), 0)
    j.axes[2] = -0.8
    assert c.feed(raw_of(j), 1) == "-a2"


def test_a_stick_is_an_axis_and_its_direction():
    j = Joy()
    rest = raw_of(j)
    c = Capture(rest, "stick")
    c.feed(raw_of(j), 0)
    j.pressed = {2}  # a button: not a stick
    assert c.feed(raw_of(j), 1) is None
    j.pressed = set()
    j.axes[3] = -0.95  # pushed down, and this pad says down is minus
    assert c.feed(raw_of(j), 2) == "a3~"
    j.axes[3] = 0.0
    c = Capture(rest, "stick")
    c.feed(raw_of(j), 0)
    j.axes[2] = 0.9
    j.axes[3] = 0.2
    assert c.feed(raw_of(j), 1) == "a2"


def test_the_controller_in_use_is_shown():
    pad = {"pad": object(), "guid": "a" * 32}
    raw = {"pad": None, "guid": GUID}
    devices = {3: dict(raw), 7: dict(pad)}
    assert pick(devices, None, None, None, {}) == 7  # nothing pressed yet: the one with a known layout
    assert pick(devices, None, None, 3, {}) == 3  # the one pressed last
    assert pick(devices, 7, None, 3, {}) == 7  # the one chosen in the panel
    assert pick(devices, 7, 3, 3, {}) == 3  # the one being mapped
    assert pick(devices, 9, None, 11, {}) == 7  # gone ones don't count
    assert pick({3: dict(raw)}, None, None, None, {}) == 3
    assert pick({}, None, None, None, {}) is None
    assert gamepad.how_read(raw, {GUID: []}) == "own" and gamepad.how_read(raw, {}) == "guess"
    assert gamepad.how_read(pad, {}) == "sdl"


def test_the_community_list_is_bundled():
    path = gamepad.controller_db()
    assert os.path.isfile(path)
    with open(path, encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip() and not ln.startswith("#")]
    assert len(lines) > 1000 and all(ln.count(",") >= 3 for ln in lines)
    assert os.path.isfile(os.path.join(os.path.dirname(path), "gamecontrollerdb-LICENSE.txt"))


def test_maps_in_the_settings_are_cleaned(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    assert clean_pad_maps({GUID: {"name": "Pad", "map": {"cross": "b0", "x": "b1"}}, "nope": {"map": {"cross": "b0"}},
                           "b" * 32: {"map": {}}}) == {GUID: {"name": "Pad", "map": {"cross": "b0"}}}
    s = Settings()
    assert s.get("pad_maps") == {}
    s.update(pad_maps={GUID: {"name": "Pad", "map": {"cross": "b2"}}})
    assert Settings().get("pad_maps")[GUID]["map"] == {"cross": "b2"}


class Commands:
    def __init__(self):
        self.q = queue.Queue()

    def put(self, item):
        self.q.put(item)

    def all(self):
        out = []
        while not self.q.empty():
            out.append(self.q.get())
        return out


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    keys = KeyPair()
    settings = Settings()
    skins = Skins(settings, folder=str(tmp_path / "skins"), skin_key=keys.public, supporter_key=keys.public, server=None)
    c = Core(settings, skins, 5001, "192.168.1.20")
    c.commands = Commands()
    return c


LOCAL = {"REMOTE_ADDR": "127.0.0.1"}


def post(client, core, path, data):
    return client.post(path, json=data, environ_base=LOCAL, headers={"X-CryptoPad": core.token})


def test_map_buttons_through_the_panel(core):
    client = create_app(core).test_client()
    assert client.post("/api/pad/save", json={"guid": GUID, "map": {"cross": "b0"}}, environ_base=LOCAL).status_code == 403
    assert post(client, core, "/api/pad/map", {"step": "start", "device": 3}).json["ok"]
    assert post(client, core, "/api/pad/map", {"step": "listen", "want": "trigger"}).json["ok"]
    assert post(client, core, "/api/pad/map", {"step": "listen", "want": "jump"}).status_code == 400
    assert post(client, core, "/api/pad/map", {"step": "end"}).json["ok"]
    assert core.commands.all() == [{"map_start": 3}, {"capture": "trigger"}, {"map_end": True}]

    r = post(client, core, "/api/pad/save", {"guid": GUID, "name": "GameSir Tarantula 8K",
                                             "map": {"cross": "b0", "circle": "b1", "l2": "a4", "bogus": "b3"}})
    assert r.json["ok"] and "saved" in r.json["text"]
    assert core.settings.get("pad_maps") == {GUID: {"name": "GameSir Tarantula 8K",
                                                    "map": {"cross": "b0", "circle": "b1", "l2": "a4"}}}
    assert core.commands.all() == [{"maps": {GUID: {"cross": "b0", "circle": "b1", "l2": "a4"}}}]
    assert post(client, core, "/api/pad/save", {"guid": GUID, "map": {"x": "b0"}}).status_code == 400
    assert post(client, core, "/api/pad/save", {"guid": "../x", "map": {"cross": "b0"}}).status_code == 400

    r = post(client, core, "/api/pad/save", {"guid": GUID, "forget": True})
    assert r.json["ok"] and "standard" in r.json["text"] and "Tarantula" in r.json["text"]
    assert core.settings.get("pad_maps") == {} and core.commands.all() == [{"maps": {}}]

    assert post(client, core, "/api/pad/raw", {"on": True}).json["ok"]
    assert post(client, core, "/api/settings", {"device": None}).json["ok"]
    assert post(client, core, "/api/settings", {"device": 7}).json["ok"]
    assert post(client, core, "/api/settings", {"device": "7"}).json["ok"]  # not a controller: ignored
    assert core.commands.all() == [{"raw": True}, {"choose": None}, {"choose": 7}]


def test_each_controller_is_logged_once(core):
    published = []
    core.hub.publish = lambda event, data: published.append((event, data))
    known = {"id": 1, "name": "DualSense Wireless Controller", "guid": "a" * 32, "how": "sdl", "counts": [15, 6, 0]}
    unknown = {"id": 2, "name": "GameSir Tarantula 8K", "guid": GUID, "how": "guess", "counts": [16, 6, 1]}
    state = {**gamepad.IDLE, "connected": True, "name": known["name"], "device": 1, "chosen": None}
    core.take_pad({**state, "devices": [known, unknown]})
    texts = [ln["text"] for ln in core.log_lines]
    assert texts[0] == "Controller connected: DualSense Wireless Controller"
    assert texts[1].startswith("Controller connected: GameSir Tarantula 8K. CryptoPad doesn't know its layout")
    # The other one in use: the panel hears of it, nothing is logged as connected again
    core.take_pad({**state, "name": unknown["name"], "device": 2, "devices": [known, unknown]})
    assert len(core.log_lines) == 2 and ("state", {}) in published
    core.take_pad({**state, "devices": [known]})
    assert core.log_lines[-1]["text"] == "Controller disconnected: GameSir Tarantula 8K"
    core.take_event({"event": "captured", "device": 2, "binding": "b4"})
    assert published[-1] == ("captured", {"device": 2, "binding": "b4"})
