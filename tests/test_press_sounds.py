"""The button sounds: the overlay plays the presses for the stream (ControlTogether's rules and recordings), on
by default at 50, saved, heard by the overlay at once; the panel stays silent; the recordings' licences carried."""

import json
import os
import re
import shutil
import subprocess

import pytest

from cryptopad import paths
from cryptopad.settings import PRESS_VOLUME, Settings, clean_volume

from .test_server import LAN, LOCAL, client, core  # noqa: F401 - the server's fixtures

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "cryptopad", "web")
SOUNDS = os.path.join(WEB, "sounds", "presses")
KINDS = ("face", "dpad", "shoulder", "trigger", "stick", "touchpad", "system")


def drain(q) -> list:
    """The events published so far: [(name, data)]."""
    out = []
    while not q.empty():
        text = q.get_nowait()
        name = re.search(r"^event: (\S+)", text, re.M).group(1)
        out.append((name, json.loads(re.search(r"^data: (.*)$", text, re.M).group(1))))
    return out


def test_on_by_default_at_fifty(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    s = Settings()
    assert s.get("press_sounds") is True
    assert s.get("press_volume") == PRESS_VOLUME == 50


@pytest.mark.parametrize("saved, on, volume", [
    ({"press_sounds": False, "press_volume": 35}, False, 35),
    ({"press_sounds": "no", "press_volume": 250}, True, 100),
    ({"press_volume": -3}, True, 0),
    ({"press_volume": "loud"}, True, 50),
    ({"press_volume": True}, True, 50),
    ({"press_volume": 62.6}, True, 63),
])
def test_a_saved_choice_is_kept_and_cleaned(tmp_path, monkeypatch, saved, on, volume):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    with open(os.path.join(paths.data_dir(), "settings.json"), "w", encoding="utf-8") as f:
        json.dump(saved, f)
    s = Settings()
    assert s.get("press_sounds") is on and s.get("press_volume") == volume


def test_clean_volume():
    assert clean_volume(float("nan")) == 50
    assert clean_volume(None, -1) == -1
    assert clean_volume(7.4) == 7


def test_the_overlay_knows_them_also_on_the_network(client):
    assert client.get("/api/overlay", environ_base=LAN).json["sound"] == {"on": True, "volume": 50}


def test_switched_and_set_in_the_panel_heard_by_the_overlay_at_once(client, core):
    post = lambda body, **kw: client.post("/api/settings", json=body, environ_base=LOCAL, **kw)
    q = core.hub.subscribe()
    assert post({"pressSounds": False}).status_code == 403  # the panel's token
    r = post({"pressSounds": False}, headers={"X-CryptoPad": core.token})
    assert r.json["ok"] and core.settings.get("press_sounds") is False
    events = drain(q)
    assert ("sound", {"on": False, "volume": 50}) in events
    assert "look" not in [name for name, _ in events]  # the controller is not drawn anew
    post({"pressSounds": True, "pressVolume": 35}, headers={"X-CryptoPad": core.token})
    assert drain(q)[0] == ("sound", {"on": True, "volume": 35})
    # Nonsense changes nothing
    post({"pressVolume": "loud", "pressSounds": "yes"}, headers={"X-CryptoPad": core.token})
    assert core.sound() == {"on": True, "volume": 35} and drain(q) == []
    assert client.get("/api/state", environ_base=LOCAL).json["sound"] == {"on": True, "volume": 35}
    assert client.get("/api/overlay", environ_base=LAN).json["sound"] == {"on": True, "volume": 35}
    # Saved for the next start
    assert Settings().get("press_volume") == 35
    core.hub.unsubscribe(q)


def test_the_overlay_brings_rules_and_recordings(client):
    js = client.get("/assets/js/presssounds.js", environ_base=LAN)
    assert js.status_code == 200 and "export class PressSounds" in js.get_data(as_text=True)
    mp3 = client.get("/assets/sounds/presses/presses.mp3", environ_base=LAN)
    head = mp3.get_data()[:3]
    assert mp3.status_code == 200 and (head == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3"))
    bank = client.get("/assets/sounds/presses/presses.json", environ_base=LAN)
    assert bank.status_code == 200 and json.loads(bank.get_data())["version"] == 1
    overlay = open(os.path.join(WEB, "js", "overlay.js"), encoding="utf-8").read()
    assert "from './presssounds.js'" in overlay and "sound(s)" in overlay


def test_the_panel_stays_silent():
    """The controller in your hands clicks already; the overlay plays the presses for the stream, nothing else."""
    panel = open(os.path.join(WEB, "js", "app.js"), encoding="utf-8").read()
    assert "presssounds" not in panel and "AudioContext" not in panel and "new Audio" not in panel
    pad = open(os.path.join(WEB, "js", "pad.js"), encoding="utf-8").read()
    assert "presssounds" not in pad and "AudioContext" not in pad


def test_every_kind_of_both_sets_inside_the_file():
    with open(os.path.join(SOUNDS, "presses.json"), encoding="utf-8") as f:
        bank = json.load(f)
    seconds = os.path.getsize(os.path.join(SOUNDS, "presses.mp3")) * 8 / 128000  # 128 kbit/s
    for name in ("ps", "xb"):
        for kind in KINDS:
            k = bank["sets"][name][kind]
            assert len(k["down"]) >= 2 and len(k["up"]) >= 1, (name, kind)
            for i in k["down"] + k["up"]:
                start, length = bank["clips"][i]
                assert 0.01 < length < 0.3 and start + length <= seconds + 0.2


def test_the_recordings_licences_are_carried():
    """Each recording CC0, listed next to the sounds (shipped) and in the README."""
    with open(os.path.join(SOUNDS, "SOURCES.md"), encoding="utf-8") as f:
        rows = [line for line in f if line.startswith("| effects/")]
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    assert len(rows) >= 10
    for row in rows:
        assert re.search(r"Freesound #\d+ .* \| CC0 1\.0 \|", row)
        number = re.search(r"Freesound #(\d+)", row).group(1)
        assert "freesound.org/people/" in row and f"/sounds/{number}/" in readme, number


def test_rules_as_controltogethers():
    """tests/js/presssounds.test.mjs in Node: the rules answer as ControlTogether's desktop to the same looks."""
    node = shutil.which("node")
    if not node:
        if os.environ.get("CI"):
            pytest.fail("Node is needed for the button sounds' rules (GitHub's runners have it)")
        pytest.skip("no Node here")
    # TAP whatever Node's default report is (newer ones print another summary when not on a terminal)
    done = subprocess.run([node, "--test", "--test-reporter=tap", os.path.join(ROOT, "tests", "js", "presssounds.test.mjs")],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-2000:]
    tests = re.search(r"^# tests (\d+)", done.stdout, re.M)
    passed = re.search(r"^# pass (\d+)", done.stdout, re.M)
    assert tests and passed and int(tests.group(1)) >= 20 and passed.group(1) == tests.group(1), done.stdout[-2000:]
