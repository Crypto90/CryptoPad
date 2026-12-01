"""Playing on the console, against tests/fake_pad_helper.py: the same interface, no network."""

import json
import os
import stat
import sys
import time

import pytest

from cryptopad import console
from cryptopad.console import Consoles, PlaySession, clean_host, console_key, run
from cryptopad.server import Core, create_app
from cryptopad.settings import Settings

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_pad_helper.py")
COMMAND = [sys.executable, FAKE]
ACCOUNT = "AQAAAAAAAAA="
PS5 = "a1b2c3d4e5f6"
PS4 = "0a0b0c0d0e0f"


def wait_for(check, seconds=5.0):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if check():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_PAD_DIR", str(tmp_path / "fake"))
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "data"))

    def calls():
        path = tmp_path / "fake" / "calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return calls


@pytest.fixture
def consoles(fake, tmp_path):
    said = []
    rumbles = []
    c = Consoles(log=lambda text, level="info": said.append((level, text)), rumble=lambda l, r: rumbles.append((l, r)),
                 find=lambda: COMMAND, folder=str(tmp_path / "data"))
    c.said, c.rumbles = said, rumbles
    yield c
    c.stop()


def test_the_program_is_found_and_made_runnable(tmp_path, monkeypatch):
    monkeypatch.delenv("CRYPTOPAD_PAD_HELPER", raising=False)
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(console.paths, "resource_dir", lambda: str(tmp_path / "bundle"))
    monkeypatch.setattr(console.paths, "program_dir", lambda: str(tmp_path / "program"))
    assert console.find_helper() is None
    inner = tmp_path / "bundle" / "helper" / "controltogether-pad-linux"
    inner.mkdir(parents=True)
    (inner / console.HELPER).write_text("#!/bin/sh\n")
    (inner / "libchiaki.so").write_text("")
    found = console.find_helper()
    assert found and found[0].endswith(console.HELPER)
    if sys.platform != "win32":
        assert os.access(found[0], os.X_OK)
    monkeypatch.setenv("CRYPTOPAD_PAD_HELPER", FAKE)
    assert console.find_helper() == [sys.executable, FAKE]
    monkeypatch.setenv("CRYPTOPAD_PAD_HELPER", str(tmp_path / "nothing"))
    assert console.find_helper() is None


@pytest.mark.skipif(sys.platform == "win32", reason="no x bit on Windows")
def test_a_program_that_may_not_run_is_copied(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "data"))
    folder = tmp_path / "ro"
    folder.mkdir()
    exe = folder / console.HELPER
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o644)
    monkeypatch.setattr(console.os, "chmod", _chmod_only_in(str(tmp_path / "data")))
    got = console._runnable(str(exe))
    assert got == str(tmp_path / "data" / "pad-helper" / console.HELPER)


def _chmod_only_in(folder):
    real = os.chmod

    def chmod(path, mode, **kw):
        if not str(path).startswith(folder):
            raise PermissionError("read-only")
        real(path, mode, **kw)
    return chmod


def test_run_reads_lines_and_errors(fake):
    events = run(COMMAND, ["discover"])
    assert [e["event"] for e in events] == ["console", "console", "done"]
    with pytest.raises(console.HelperError) as e:
        run(COMMAND, ["register", "--host", "192.0.2.10", "--target", "ps5"], secret={"pin": "0", "account_id": ACCOUNT})
    assert e.value.code == "wrong_pin" and "PIN" in e.value.text
    with pytest.raises(console.HelperError) as e:
        run([sys.executable, "-c", "import sys; sys.exit(3)"], [])
    assert e.value.code == "exit"
    with pytest.raises(console.HelperError) as e:
        run([sys.executable, "-c", "import time; time.sleep(5)"], [], timeout=0.3)
    assert e.value.code == "timeout"


def test_find_link_wake_and_forget(consoles, fake, tmp_path):
    r = consoles.discover()
    assert r["ok"] and "PS5-Living-Room" in r["text"]
    rows = {c["key"]: c for c in consoles.state()["consoles"]}
    assert rows[PS5]["state"] == "ready" and rows[PS4]["state"] == "standby" and not rows[PS5]["linked"]
    # Linking wants the account, then the PIN
    assert "account" in consoles.register(PS5, "12345678")["text"]
    assert consoles.link_account("not an address")["ok"] is False
    assert consoles.link_account(ACCOUNT)["ok"] and consoles.state()["account"]
    assert "8 digits" in consoles.register(PS5, "1234")["text"]
    r = consoles.register(PS5, "0000 0000")
    assert not r["ok"] and "did not take this PIN" in r["text"]
    r = consoles.register(PS5, "1234 5678")
    assert r["ok"], r
    assert consoles.state()["consoles"][0]["linked"]
    # The keys: in the file, for this user only, never in the panel's state or the log or on a command line
    path = tmp_path / "data" / "consoles.json"
    saved = json.loads(path.read_text())
    assert saved["account_id"] == ACCOUNT and saved["consoles"][PS5]["rp_key"] == "00112233445566778899aabbccddeeff"
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    shown = json.dumps(consoles.state()) + json.dumps(consoles.said)
    for secret in ("6b657931", "00112233445566778899aabbccddeeff", "12345678", ACCOUNT):
        assert secret not in shown
        assert not any(secret in " ".join(c["argv"]) for c in fake())
    # Waking a linked console
    assert consoles.register(PS4, "12345678")["ok"]
    assert consoles.wake(PS4)["ok"]
    assert consoles.discover(host="192.0.2.11")["ok"]
    assert {c["key"]: c for c in consoles.state()["consoles"]}[PS4]["state"] == "ready"
    assert consoles.forget(PS4)["ok"] and PS4 not in json.loads(path.read_text())["consoles"]
    # Kept across a restart
    again = Consoles(find=lambda: COMMAND, folder=str(tmp_path / "data"))
    assert again.state()["account"] and [c["key"] for c in again.state()["consoles"]] == [PS5]


def test_addresses_typed_in():
    assert clean_host(" 192.168.1.20 ") == "192.168.1.20"
    assert clean_host("ps5.local") == "ps5.local"
    for bad in ("", "1.2.3.4; rm -rf /", "--host", "-x", "a b", "$(id)", None, 5):
        assert clean_host(bad) == ""
    assert console_key("A1:B2:C3:D4:E5:F6") == PS5


def test_no_console_found(consoles):
    r = consoles.discover(host="192.0.2.99")
    assert not r["ok"] and "No console answered" in r["text"]
    assert "not an address" in consoles.discover(host="--help")["text"]


def test_play_forwards_the_controller_and_stops(consoles, fake):
    consoles.discover()
    consoles.link_account(ACCOUNT)
    consoles.register(PS5, "12345678")
    assert consoles.play(PS5, dualsense=True)["ok"]
    assert wait_for(lambda: consoles.status == "playing"), consoles.text
    assert consoles.state()["playingName"] == "PS5-Living-Room"
    assert "Already playing" in consoles.play(PS5)["text"]
    pad = {"connected": True, "buttons": 1, "l2": 255, "r2": 0, "lx": -32768, "ly": 32767, "rx": 5, "ry": -5, "name": "DualSense"}
    consoles.feed(pad)
    assert wait_for(lambda: consoles.rumbles == [(200, 100)])
    consoles.feed({**pad, "buttons": 0})
    consoles.feed({"connected": False, "buttons": 4})  # put away: nothing stays pressed
    assert wait_for(lambda: [c["state"] for c in fake() if c["kind"] == "state"][-1:] == [dict.fromkeys(console.STATE_KEYS, 0)])
    states = [c["state"] for c in fake() if c["kind"] == "state"]
    assert states[0] == {"buttons": 1, "l2": 255, "r2": 0, "lx": -32768, "ly": 32767, "rx": 5, "ry": -5}
    assert [c["dualsense"] for c in fake() if c["kind"] == "play"] == [True]
    consoles.stop()
    assert wait_for(lambda: consoles.status == "idle" and consoles.session is None)
    assert consoles.rumbles[-1] == (0, 0)
    assert consoles.state()["ended"] == ""  # stopped by you: nothing to tell
    assert consoles.forget(PS5)["ok"]


def test_play_wakes_a_console_in_rest_mode_first(consoles, fake):
    consoles.discover()
    consoles.link_account(ACCOUNT)
    consoles.register(PS4, "12345678")
    assert {c["key"]: c for c in consoles.state()["consoles"]}[PS4]["state"] == "standby"
    assert consoles.play(PS4)["ok"] and consoles.status == "waking"
    assert wait_for(lambda: consoles.status == "playing"), consoles.text
    kinds = [c["argv"][0] for c in fake()]
    assert kinds.index("wake") < kinds.index("play")


def test_the_console_ends_it(consoles, fake):
    consoles.discover()
    consoles.link_account(ACCOUNT)
    consoles.register(PS5, "12345678")
    consoles.play(PS5)
    assert wait_for(lambda: consoles.status == "playing")
    consoles.feed({"connected": True, "buttons": (1 << 15) | (1 << 13)})
    assert wait_for(lambda: consoles.status == "idle")
    assert "rest mode" in consoles.text and "rest mode" in consoles.state()["ended"]


def test_a_session_that_cannot_start(consoles, fake):
    consoles.discover()
    consoles.link_account(ACCOUNT)
    consoles.register(PS5, "12345678")
    consoles.find = lambda: [sys.executable, "-c", "import sys; sys.stdin.readline(); sys.exit(4)"]
    assert consoles.play(PS5)["ok"]
    assert wait_for(lambda: consoles.status == "idle" and consoles.session is None)
    assert "could not be reached" in consoles.text and "could not be reached" in consoles.state()["ended"]


def test_the_panels_api(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "data"))

    class NoSkins:
        def on_change(self, f):
            pass

        def state(self):
            return {}

    c = Consoles(find=lambda: COMMAND, folder=str(tmp_path / "data"))
    core = Core(Settings(), NoSkins(), 5001, "192.168.1.20", consoles=c)
    client = create_app(core).test_client()
    local = {"REMOTE_ADDR": "127.0.0.1"}
    post = lambda path, body: client.post(path, json=body, environ_base=local, headers={"X-CryptoPad": core.token})  # noqa: E731
    assert client.post("/api/console/find", json={}, environ_base=local).status_code == 403  # no token
    assert client.post("/api/console/find", json={}, environ_base={"REMOTE_ADDR": "192.168.1.50"},
                       headers={"X-CryptoPad": core.token}).status_code == 403  # not from this computer
    assert post("/api/console/find", {}).json["ok"]
    assert post("/api/console/account", {"pasted": ACCOUNT}).json["ok"]
    assert post("/api/console/link", {"key": PS5, "pin": "12345678"}).json["ok"]
    state = client.get("/api/state", environ_base=local).json["console"]
    assert state["helper"] and state["account"] and state["consoles"][0]["linked"]
    assert state["loginUrl"].startswith("https://auth.api.sonyentertainmentnetwork.com/")
    assert "rp_key" not in json.dumps(state) and "6b657931" not in json.dumps(state)
    core.pad = {"connected": True, "kind": 1}
    assert post("/api/console/play", {"key": PS5}).json["ok"]
    assert wait_for(lambda: c.status == "playing")
    core.take_pad({"connected": True, "kind": 1, "name": "DualSense", "buttons": 2, "l2": 0, "r2": 0, "lx": 0, "ly": 0,
                   "rx": 0, "ry": 0, "devices": []})
    assert wait_for(lambda: any(x["kind"] == "state" and x["state"]["buttons"] == 2 for x in fake()))
    assert [x["dualsense"] for x in fake() if x["kind"] == "play"] == [True]
    # The demo is never sent to the console
    core.demo = True
    sent = len([x for x in fake() if x["kind"] == "state"])
    time.sleep(0.2)
    assert len([x for x in fake() if x["kind"] == "state"]) == sent
    assert post("/api/console/stop", {}).json["ok"]
    assert wait_for(lambda: c.status == "idle")
    assert post("/api/console/forget", {"key": PS5}).json["ok"]
