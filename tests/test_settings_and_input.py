import json
import os
import re

import pytest

from cryptopad import gamepad, paths
from cryptopad.settings import (COLOURS, DRAWN_FROM, NEAREST, OLD_TEMPLATES, SHAPE_COLOURS, Settings, clean_look, colour_for,
                                colour_name)
from cryptopad.skins import clean_code, tease_data_url


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(paths, "program_dir", lambda: str(tmp_path / "program"))
    (tmp_path / "program").mkdir()
    return tmp_path


def test_defaults_and_owner_token(data):
    s = Settings()
    assert s.get("look") == "colours"
    assert s.get("colours") == {"ds": "PS5", "ds4": "", "xb": ""}
    assert s.get("shape") == ""
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", s.get("owner"))
    assert Settings().get("owner") == s.get("owner")  # kept


@pytest.mark.parametrize("template", sorted(OLD_TEMPLATES))
def test_old_skins_are_taken_over(data, template):
    (data / "program" / "cryptopad_settings.json").write_text(json.dumps({"template": template, "port": 5050}))
    s = Settings()
    shape, colour, folder = OLD_TEMPLATES[template]
    assert s.get("shape") == shape
    assert s.get("look") == "colours"
    assert s.get("port") == 5050
    assert colour in COLOURS
    # The same pictures as before, on the same controller
    assert colour_for(shape, s.get("colours")) == (template, False)


def test_last_template_file(data):
    (data / "program" / ".last_template").write_text("Xbox (blue)\n")
    s = Settings()
    assert s.get("shape") == "xb" and colour_for("xb", s.get("colours"))[0] == "Xbox (blue)"


def test_broken_settings_fall_back(data):
    s = Settings()
    with open(s.path, "w") as f:
        f.write("{not json")
    assert Settings().get("look") == "colours"


def test_clean_look():
    assert clean_look("skin:night-drive") == "skin:night-drive"
    assert clean_look("skin:") == "colours"
    assert clean_look("colours") == "colours"
    assert clean_look(None) == "colours"


def test_each_controller_its_own_colours():
    assert len(SHAPE_COLOURS["ds"]) == 14 and len(SHAPE_COLOURS["ds4"]) == 15 and len(SHAPE_COLOURS["xb"]) == 17
    # No PS5 edition name on another controller: each its own colours' names
    assert [colour_name(f) for f in SHAPE_COLOURS["ds4"]] == [
        "Black", "White", "Blue", "Red", "Dracula", "Gold", "Silver", "Rose Gold", "Midnight Blue", "Steel Black",
        "Titanium Blue", "Electric Purple", "Sunset Orange", "Green Camouflage", "Crystal"]
    assert [colour_name(f) for f in SHAPE_COLOURS["xb"]] == [
        "Black", "White", "Blue", "Dracula", "Pulse Red", "Shock Blue", "Electric Volt", "Deep Pink", "Velocity Green",
        "Astral Purple", "Stellar Shift", "Mineral Camo", "Arctic Camo", "Elite Series 2", "Elite Core White",
        "Elite Core Red", "Elite Core Blue"]
    editions = {colour_name(f) for f in COLOURS} - {"White", "Black"}
    assert not editions & {colour_name(f) for f in SHAPE_COLOURS["ds4"] + SHAPE_COLOURS["xb"]}
    assert colour_name("PS5 (30th anniversary)") == "30th Anniversary" and colour_name("PS5") == "White"
    # Not picked: the nearest; picked: the pick; a PS5 colour on the Xbox is never used
    assert colour_for("xb", {"ds": "PS5 (30th anniversary)"}) == ("Xbox (white)", True)
    assert colour_for("xb", {"ds": "PS5 (30th anniversary)", "xb": "Xbox (blue)"}) == ("Xbox (blue)", False)
    assert colour_for("xb", {"ds": "PS5", "xb": "PS5 (nova pink)"}) == ("Xbox (white)", True)
    assert colour_for("ds", {"ds": "PS5 (nova pink)", "xb": "Xbox (blue)"}) == ("PS5 (nova pink)", False)


def test_the_nearest_colour_on_ps4_and_xbox():
    # The same table as ControlTogether's, each PS5 colour on the PS4 and on the Xbox
    assert set(NEAREST) == set(COLOURS)
    for ps4, xbox in NEAREST.values():
        assert ps4 in SHAPE_COLOURS["ds4"] and xbox in SHAPE_COLOURS["xb"]
    assert colour_for("ds4", {"ds": "PS5 (nova pink)"}) == ("PS4 (rose gold)", True)
    assert colour_for("xb", {"ds": "PS5 (nova pink)"}) == ("Xbox (deep pink)", True)
    assert colour_for("ds4", {"ds": "PS5 (gray camouflage)"}) == ("PS4 (steel black)", True)
    assert colour_for("xb", {"ds": "PS5 (gray camouflage)"}) == ("Xbox (mineral camo)", True)
    assert colour_for("xb", {"ds": "PS5 (cobalt blue)"}) == ("Xbox (shock blue)", True)
    assert colour_for("ds4", {"ds": "PS5 (starlight blue)"}) == ("PS4 (crystal)", True)
    # Picked, a new colour is drawn
    assert colour_for("xb", {"ds": "PS5", "xb": "Xbox (elite series 2)"}) == ("Xbox (elite series 2)", False)


def test_a_colour_this_version_does_not_know_is_the_nearest(data):
    # Say a newer CryptoPad or ControlTogether wrote a colour this one has no pictures of
    colours = {"ds": "PS5 (cosmic red)", "ds4": "PS4 (jet black)", "xb": "Xbox (some new red)"}
    assert colour_for("ds4", colours) == ("PS4 (red)", True)
    assert colour_for("xb", colours) == ("Xbox (pulse red)", True)
    Settings().update(colours=colours)
    assert Settings().get("colours") == {"ds": "PS5 (cosmic red)", "ds4": "", "xb": ""}  # read back: not picked


def test_drawn_colours_bring_only_what_they_change():
    pads = os.path.join(paths.web_dir(), "pad")
    assert set(DRAWN_FROM) == set(SHAPE_COLOURS["ds4"][5:]) | set(SHAPE_COLOURS["xb"][4:])
    for folder, drawn_from in DRAWN_FROM.items():
        own = sorted(os.listdir(os.path.join(pads, folder)))
        assert "base.svg" in own and set(own) <= set(os.listdir(os.path.join(pads, drawn_from))), folder
        for name in own:
            with open(os.path.join(pads, folder, name), "rb") as a, open(os.path.join(pads, drawn_from, name), "rb") as b:
                assert a.read() != b.read(), f"{folder}/{name} is the same as {drawn_from}'s"
    assert sorted(os.listdir(os.path.join(pads, "Xbox (elite series 2)"))) == ["abxy.svg", "base.svg"]


def test_codes_are_cleaned():
    assert clean_code("abcd efgh jkmn pqrs") == "ABCD-EFGH-JKMN-PQRS"
    assert clean_code("ABCD-EFGH-JKMN-PQRS") == "ABCD-EFGH-JKMN-PQRS"
    assert clean_code("ABCD-EFGH-JKMN-PQR0") is None  # no 0, 1, I or O
    assert clean_code("short") is None


def test_tease_pictures():
    import base64
    import struct
    import zlib

    def png(w, h):
        raw = b"".join(b"\0" + b"\x80\x40\x20" * w for _ in range(h))
        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

    assert tease_data_url(base64.b64encode(png(9, 7)).decode()).startswith("data:image/png;base64,")
    assert tease_data_url(base64.b64encode(png(64, 64)).decode()) == ""
    assert tease_data_url("not base64!") == ""
    assert tease_data_url(base64.b64encode(b"GIF89a....").decode()) == ""


def test_kinds_by_name():
    assert gamepad.kind_of("PS5 Controller") == gamepad.KIND_DUALSENSE
    assert gamepad.kind_of("DualSense Wireless Controller") == gamepad.KIND_DUALSENSE
    assert gamepad.kind_of("PS4 Controller") == gamepad.KIND_DUALSHOCK
    assert gamepad.kind_of("Xbox Series X Controller") == gamepad.KIND_XBOX
    assert gamepad.kind_of("XInput Controller") == gamepad.KIND_XBOX
    assert gamepad.kind_of("Nintendo Switch Pro Controller") == gamepad.KIND_OTHER


class FakeController:
    def __init__(self, buttons=(), axes=None):
        self.buttons = set(buttons)
        self.axes = axes or {}

    def get_button(self, n):
        if n == 20 and "old" in self.buttons:
            raise ValueError("no touchpad in this SDL")
        return n in self.buttons

    def get_axis(self, n):
        return self.axes.get(n, 0)


def test_sdl_controller_by_place():
    c = FakeController(buttons={0, 3, 9, 11, 20}, axes={0: -32768, 1: 32767, 4: 32767, 5: 0})
    s = gamepad.read_controller(c)
    b = gamepad.BITS
    assert s["buttons"] == b["cross"] | b["triangle"] | b["l1"] | b["up"] | b["touchpad"]
    assert (s["lx"], s["ly"], s["l2"], s["r2"]) == (-32768, 32767, 255, 0)


def test_sdl_without_touchpad_button():
    s = gamepad.read_controller(FakeController(buttons={"old", 1}))
    assert s["buttons"] == gamepad.BITS["circle"]


class FakeJoystick:
    def __init__(self, buttons, axes, hat=(0, 0), count=14):
        self.b, self.a, self.hat, self.count = buttons, axes, hat, count

    def get_numbuttons(self):
        return self.count

    def get_numaxes(self):
        return len(self.a)

    def get_numhats(self):
        return 1

    def get_button(self, i):
        return 1 if i in self.b else 0

    def get_axis(self, i):
        return self.a[i]

    def get_hat(self, i):
        return self.hat


def test_raw_playstation_layout():
    j = FakeJoystick({0, 13}, [0.0, 0.0, 0.0, 0.0, 1.0, -1.0], hat=(1, 1))
    s = gamepad.read_joystick(j, gamepad.KIND_DUALSHOCK)
    b = gamepad.BITS
    assert s["buttons"] == b["square"] | b["touchpad"] | b["up"] | b["right"]
    assert (s["l2"], s["r2"]) == (255, 0)


def test_demo_moves():
    a, b = gamepad.demo_state(0.0), gamepad.demo_state(1.0)
    assert a["connected"] and a != b
