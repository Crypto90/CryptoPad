"""Playing on the console, against tests/fake_pad_helper.py: controltogether-pad's interface, no network."""

import json
import os
import stat
import sys
import time

import pytest

from cryptopad import console
from cryptopad.console import Consoles, clean_host, console_key, run
from cryptopad.server import Core, create_app
from cryptopad.settings import Settings

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_pad_helper.py")
COMMAND = [sys.executable, FAKE]
ACCOUNT = "AQAAAAAAAAA="
PS5 = "a1b2c3d4e5f6"
PS4 = "0a0b0c0d0e0f"
OFFICE = "aabbccddeeff"
STEAM = "gc-" + "7f3a9c01" * 4
GAMING_PC = "gc-" + "55aa1002" * 4
STUDIO = "gc-" + "0c0ffe03" * 4
DESK = "gc-" + "d35c0004" * 4
GC_SECRETS = ("87654321", "5e5e5e5e")
SECRETS = ("6334356135653266", "00112233445566778899aabbccddeeff", "12345678", ACCOUNT)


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
    monkeypatch.delenv("FAKE_PAD_PROTOCOL", raising=False)

    def calls():
        path = tmp_path / "fake" / "calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return calls


@pytest.fixture
def consoles(fake, tmp_path):
    said, rumbles, leds = [], [], []
    c = Consoles(log=lambda text, level="info": said.append((level, text)),
                 rumble=lambda l, r, hold=True: rumbles.append((l, r, hold)), led=lambda *rgb: leds.append(rgb),
                 find=lambda: COMMAND, folder=str(tmp_path / "data"))
    c.said, c.rumbles, c.leds = said, rumbles, leds
    yield c
    c.stop()


def linked(consoles, *keys):
    consoles.discover()
    consoles.link_account(ACCOUNT)
    for key in keys:
        assert consoles.register(key, "12345678")["ok"]


def states(fake):
    return [c["state"] for c in fake() if c["kind"] == "state"]


def test_the_program_is_found_and_made_runnable(tmp_path, monkeypatch):
    monkeypatch.delenv("CRYPTOPAD_PAD_HELPER", raising=False)
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(console.paths, "resource_dir", lambda: str(tmp_path / "bundle"))
    monkeypatch.setattr(console.paths, "program_dir", lambda: str(tmp_path / "program"))
    assert console.find_helper() is None
    inner = tmp_path / "bundle" / "helper" / "linux"
    inner.mkdir(parents=True)
    (inner / console.HELPER).write_text("#!/bin/sh\n")
    (inner / "LICENSE.txt").write_text("AGPL")
    found = console.find_helper()
    assert found and found[0].endswith(console.HELPER)
    if sys.platform != "win32":
        assert os.access(found[0], os.X_OK)
    monkeypatch.setenv("CRYPTOPAD_PAD_HELPER", FAKE)
    assert console.find_helper() == [sys.executable, FAKE]
    monkeypatch.setenv("CRYPTOPAD_PAD_HELPER", str(tmp_path / "nothing"))
    assert console.find_helper() is None


def test_unzipped_next_to_cryptopad(tmp_path, monkeypatch):
    monkeypatch.delenv("CRYPTOPAD_PAD_HELPER", raising=False)
    monkeypatch.setattr(console.paths, "resource_dir", lambda: str(tmp_path / "bundle"))
    monkeypatch.setattr(console.paths, "program_dir", lambda: str(tmp_path / "program"))
    (tmp_path / "program").mkdir()
    (tmp_path / "program" / console.HELPER).write_text("#!/bin/sh\n")
    assert console.find_helper()[0] == str(tmp_path / "program" / console.HELPER)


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


def test_the_version_and_protocol(fake, monkeypatch):
    if sys.platform == "darwin":
        monkeypatch.setattr(console, "_mac_major", lambda: 15)
    assert console.check_version(COMMAND) == {"state": "ok", "version": "0.0-fake", "text": ""}
    monkeypatch.setenv("FAKE_PAD_PROTOCOL", "2")
    got = console.check_version(COMMAND)
    assert got["state"] == "unusable" and "update CryptoPad" in got["text"]
    got = console.check_version([sys.executable, "-c", "import sys; sys.exit(9)"])
    assert got["state"] == "unusable" and "does not run" in got["text"]
    if sys.platform == "darwin":
        monkeypatch.setattr(console, "_mac_major", lambda: 14)
        assert "macOS 15" in console.check_version(COMMAND)["text"]


def test_the_panel_learns_the_version(consoles, monkeypatch):
    monkeypatch.setattr(console, "_mac_major", lambda: 15)
    assert consoles.state()["helperState"] == "checking"
    assert wait_for(lambda: consoles.state()["helperState"] == "ok")
    assert consoles.state()["helperVersion"] == "0.0-fake" and consoles.state()["helper"]
    consoles.find = lambda: None
    assert consoles.state()["helperState"] == "missing" and not consoles.state()["helper"]


def test_run_reads_lines_and_errors(fake):
    events = run(COMMAND, ["discover"])
    assert [e["event"] for e in events] == ["console"] * 3 + ["game_computer"] * 4 + ["done"]
    with pytest.raises(console.HelperError) as e:
        run(COMMAND, ["register", "--host", "192.0.2.10", "--target", "ps5"], secret={"pin": "0", "account_id": ACCOUNT})
    assert e.value.code == "register_failed"
    with pytest.raises(console.HelperError) as e:
        run(COMMAND, ["register", "--host", "192.0.2.10", "--target", "ps5"], secret={"pin": 1})
    assert e.value.code == "bad_input"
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
    assert (rows[PS5]["state"], rows[PS4]["state"], rows[OFFICE]["state"]) == ("ready", "standby", "unknown")
    assert not rows[PS5]["linked"]
    # Linking wants the account, then the PIN
    assert "account" in consoles.register(PS5, "12345678")["text"]
    assert consoles.link_account("not an address")["ok"] is False
    assert consoles.link_account(ACCOUNT)["ok"] and consoles.state()["account"]
    assert "8 digits" in consoles.register(PS5, "1234")["text"]
    r = consoles.register(PS5, "0000 0000")
    assert not r["ok"] and "Check the PIN" in r["text"]
    r = consoles.register(PS5, "1234 5678")
    assert r["ok"], r
    assert {c["key"]: c for c in consoles.state()["consoles"]}[PS5]["linked"]
    # The keys: in the file, for this user only, never in the panel's state or the log or on a command line
    path = tmp_path / "data" / "consoles.json"
    saved = json.loads(path.read_text())
    assert saved["account_id"] == ACCOUNT and saved["consoles"][PS5]["rp_key"] == "00112233445566778899aabbccddeeff"
    assert saved["consoles"][PS5]["server_mac"] == PS5
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    shown = json.dumps(consoles.state()) + json.dumps(consoles.said)
    for secret in SECRETS:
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


def test_keys_that_are_not_keys_are_refused(consoles, fake, monkeypatch):
    consoles.discover()
    consoles.link_account(ACCOUNT)
    monkeypatch.setattr(console, "run", lambda *a, **k: [{"event": "registered", "server_mac": "a1b2c3d4e5f6",
                                                          "regist_key": "xyz", "rp_key": "00" * 16, "rp_key_type": 2}])
    r = consoles.register(PS5, "12345678")
    assert not r["ok"] and "no keys" in r["text"]


def test_addresses_typed_in():
    assert clean_host(" 192.168.1.20 ") == "192.168.1.20"
    assert clean_host("ps5.local") == "ps5.local"
    for bad in ("", "1.2.3.4; rm -rf /", "--host", "-x", "a b", "$(id)", None, 5):
        assert clean_host(bad) == ""
    assert console_key("A1:B2:C3:D4:E5:F6") == PS5


def test_no_console_found(consoles):
    r = consoles.discover(host="192.0.2.99")
    assert not r["ok"] and "Nothing answered" in r["text"]
    assert "not an address" in consoles.discover(host="--help")["text"]


def test_play_forwards_the_controller_and_stops(consoles, fake):
    linked(consoles, PS5)
    assert consoles.play(PS5, dualsense=True)["ok"]
    assert wait_for(lambda: consoles.status == "playing"), consoles.text
    assert consoles.state()["playingName"] == "PS5-Living-Room"
    assert "Already playing" in consoles.play(PS5)["text"]
    pad = {"connected": True, "buttons": 1, "l2": 255, "r2": 0, "lx": -32768, "ly": 32767, "rx": 5, "ry": -5, "name": "DualSense"}
    consoles.feed(pad)
    assert wait_for(lambda: consoles.rumbles == [(200, 100, True)])
    consoles.feed({**pad, "buttons": 2})  # Circle: haptics, as a short pulse
    assert wait_for(lambda: (120, 60, False) in consoles.rumbles and (0, 0, True) in consoles.rumbles)
    consoles.feed({**pad, "buttons": 8})  # Triangle: the light bar
    assert wait_for(lambda: consoles.leds == [(255, 0, 64)])
    consoles.feed({**pad, "buttons": 4096})  # Options: the console's vibration setting "weak"
    time.sleep(0.2)
    consoles.feed({**pad, "buttons": 1})
    assert wait_for(lambda: consoles.rumbles[-1] == (80, 40, True))
    consoles.feed({"connected": False, "buttons": 4})  # put away: nothing stays pressed
    assert wait_for(lambda: states(fake)[-1:] == [dict.fromkeys(console.STATE_KEYS, 0)])
    assert states(fake)[0] == {"buttons": 1, "l2": 255, "r2": 0, "lx": -32768, "ly": 32767, "rx": 5, "ry": -5}
    assert [(c["dualsense"], c["retry"]) for c in fake() if c["kind"] == "play"] == [(True, 20)]
    consoles.stop()
    assert wait_for(lambda: consoles.status == "idle" and consoles.session is None)
    assert consoles.rumbles[-1] == (0, 0, True)
    assert consoles.state()["ended"] == ""  # stopped by you: nothing to tell
    assert consoles.text == "Stopped playing on PS5-Living-Room."


def test_play_wakes_a_console_in_rest_mode_first(consoles, fake):
    linked(consoles, PS4)
    assert {c["key"]: c for c in consoles.state()["consoles"]}[PS4]["state"] == "standby"
    assert consoles.play(PS4)["ok"] and consoles.status == "waking"
    assert wait_for(lambda: consoles.status == "playing"), consoles.text
    kinds = [c["argv"][0] for c in fake()]
    assert kinds.index("wake") < kinds.index("play")
    assert [c["retry"] for c in fake() if c["kind"] == "play"] == [45]


def test_the_console_asks_for_its_passcode(consoles, fake):
    linked(consoles, OFFICE)
    assert consoles.login_pin("1234")["ok"] is False  # nothing asked yet
    consoles.play(OFFICE)
    assert wait_for(lambda: consoles.state()["pinWanted"])
    assert consoles.status == "connecting" and not consoles.state()["pinIncorrect"]
    assert "digits" in consoles.login_pin("12")["text"]
    assert consoles.login_pin("9999")["ok"]
    assert wait_for(lambda: consoles.state()["pinIncorrect"])
    assert consoles.login_pin("1234")["ok"]
    assert wait_for(lambda: consoles.status == "playing")
    assert not consoles.state()["pinWanted"]
    assert "1234" not in json.dumps(consoles.said) + json.dumps(consoles.state())
    assert [c["length"] for c in fake() if c["kind"] == "login_pin"] == [4, 4]


def test_rest_mode_from_the_panel(consoles, fake):
    linked(consoles, PS5)
    assert consoles.standby()["ok"] is False
    consoles.play(PS5)
    assert wait_for(lambda: consoles.status == "playing")
    assert consoles.standby()["ok"]
    assert wait_for(lambda: consoles.status == "idle")
    assert consoles.text == "PS5-Living-Room went to rest mode." and consoles.state()["ended"] == ""


def test_the_console_ends_it(consoles, fake):
    linked(consoles, PS5)
    consoles.play(PS5)
    assert wait_for(lambda: consoles.status == "playing")
    consoles.feed({"connected": True, "buttons": (1 << 15) | (1 << 13)})
    assert wait_for(lambda: consoles.status == "idle")
    assert consoles.state()["ended"] == "PS5-Living-Room: The console ended the session."
    assert consoles.said.count(("warn", "Remote Play (console_disconnected): fake: PS + Create")) == 1


def test_a_line_the_program_cannot_read(consoles, fake):
    linked(consoles, PS5)
    consoles.play(PS5)
    assert wait_for(lambda: consoles.status == "playing")
    consoles.session._write("not json")
    consoles.session._write("{]")
    assert wait_for(lambda: any("skipped a line" in text for _, text in consoles.said))
    time.sleep(0.2)
    assert sum("skipped a line" in text for _, text in consoles.said) == 1
    assert consoles.status == "playing"


def test_a_session_that_cannot_start(consoles, fake):
    linked(consoles, PS5)
    consoles.find = lambda: [sys.executable, "-c", "import sys; sys.stdin.readline(); sys.exit(4)"]
    assert consoles.play(PS5)["ok"]
    assert wait_for(lambda: consoles.status == "idle" and consoles.session is None)
    assert "could not be reached" in consoles.text and "could not be reached" in consoles.state()["ended"]


def test_the_helpers_log_goes_to_a_file(consoles, fake, tmp_path):
    linked(consoles, PS5)
    consoles.find = lambda: [sys.executable, "-c",
                             "import sys; sys.stdin.readline(); print('[E] something for people', file=sys.stderr); sys.exit(1)"]
    consoles.play(PS5)
    assert wait_for(lambda: consoles.status == "idle")
    log = tmp_path / "data" / console.LOG
    assert wait_for(lambda: log.exists() and "[E] something for people" in log.read_text())


def test_the_panels_api(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(console, "_mac_major", lambda: 15)  # whatever macOS the test runs on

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
    for path in ("/api/console/find", "/api/console/passcode", "/api/console/rest"):
        assert client.post(path, json={}, environ_base=local).status_code == 403  # no token
        assert client.post(path, json={}, environ_base={"REMOTE_ADDR": "192.168.1.50"},
                           headers={"X-CryptoPad": core.token}).status_code == 403  # not from this computer
    assert post("/api/console/find", {}).json["ok"]
    assert post("/api/console/account", {"pasted": ACCOUNT}).json["ok"]
    assert post("/api/console/link", {"key": OFFICE, "pin": "12345678"}).json["ok"]
    state = client.get("/api/state", environ_base=local).json["console"]
    assert state["helper"] and state["account"] and {r["key"]: r for r in state["consoles"]}[OFFICE]["linked"]
    assert state["loginUrl"].startswith("https://auth.api.sonyentertainmentnetwork.com/")
    assert "rp_key" not in json.dumps(state) and "6334356135653266" not in json.dumps(state)
    core.pad = {"connected": True, "kind": 1}
    assert post("/api/console/play", {"key": OFFICE}).json["ok"]
    assert wait_for(lambda: client.get("/api/state", environ_base=local).json["console"]["pinWanted"])
    assert post("/api/console/passcode", {"pin": "1234"}).json["ok"]
    assert wait_for(lambda: c.status == "playing")
    core.take_pad({"connected": True, "kind": 1, "name": "DualSense", "buttons": 2, "l2": 0, "r2": 0, "lx": 0, "ly": 0,
                   "rx": 0, "ry": 0, "devices": []})
    assert wait_for(lambda: any(x["kind"] == "state" and x["state"]["buttons"] == 2 for x in fake()))
    assert [x["dualsense"] for x in fake() if x["kind"] == "play"] == [True]
    assert post("/api/console/rest", {}).json["ok"]
    assert wait_for(lambda: c.status == "idle")
    assert post("/api/console/forget", {"key": OFFICE}).json["ok"]


# ------------------------------------------------------------------ ControlTogether game computers


def paired(consoles, key, pin="87654321"):
    assert consoles.pair(key)["ok"]
    assert wait_for(lambda: (consoles.state()["pairing"] or {}).get("stage") == "pin")
    r = consoles.pair_pin(pin)
    assert r["ok"], r
    assert wait_for(lambda: consoles.state()["pairing"] is None)
    return consoles.state()["pairResult"]


def test_game_computers_are_found_with_the_consoles(consoles):
    assert consoles.discover()["ok"]
    rows = {r["key"]: r for r in consoles.state()["consoles"]}
    assert rows[STEAM] == {"key": STEAM, "name": "Steam-Machine", "target": "gc", "host": "192.0.2.30", "state": "ready",
                           "linked": False, "kind": "steammachine", "system": "linux", "busyWith": "", "game": "Celeste",
                           "version": "0.9.9", "canWake": True}
    assert (rows[GAMING_PC]["state"], rows[GAMING_PC]["busyWith"], rows[GAMING_PC]["canWake"]) == ("busy", "Alex on MacBook", False)
    assert rows[STUDIO]["state"] == "app_only"
    assert rows[PS5]["target"] == "ps5" and "kind" not in rows[PS5]
    assert consoles.found[GAMING_PC]["port"] == 9500


def test_pairing_with_the_pin_on_its_screen(consoles, fake, tmp_path):
    consoles.discover()
    assert "set it up as a game computer" in consoles.pair(STUDIO)["text"]  # only the app: nothing to pair with
    assert consoles.pair_pin("87654321")["ok"] is False  # nothing asked yet
    assert consoles.pair(STEAM)["ok"]
    assert "Already pairing" in consoles.pair(STEAM)["text"]
    assert wait_for(lambda: consoles.state()["pairing"]["stage"] == "pin")
    assert consoles.state()["pairing"]["onScreen"] is True and consoles.state()["pairing"]["seconds"] == 300
    assert "8 digits" in consoles.pair_pin("123")["text"]
    assert consoles.pair_pin("8765 4321")["ok"]
    assert wait_for(lambda: consoles.state()["pairing"] is None)
    assert consoles.state()["pairResult"] == {"ok": True, "text": "Paired with Steam-Machine: it can be played on now."}
    assert {r["key"]: r for r in consoles.state()["consoles"]}[STEAM]["linked"]
    saved = json.loads((tmp_path / "data" / "consoles.json").read_text())
    gc = saved["consoles"][STEAM]
    assert gc["pair_key"] == "5e" * 32 and gc["app_id"] == "a1" * 16 and gc["id"] == "7f3a9c01" * 4
    assert (gc["target"], gc["port"], gc["wake"], gc["kind"]) == ("gc", 9413, ["aa:bb:cc:dd:ee:01"], "steammachine")
    assert saved["app_id"] == "a1" * 16  # the first one, for every later pairing
    shown = json.dumps(consoles.state()) + json.dumps(consoles.said)
    for secret in GC_SECRETS:
        assert secret not in shown
        assert not any(secret in " ".join(c["argv"]) for c in fake())
    assert [c["length"] for c in fake() if c["kind"] == "pair"] == [8]
    # The next pairing, with any game computer, says who CryptoPad is: --app-id
    assert paired(consoles, GAMING_PC)["ok"]
    starts = [c for c in fake() if c["kind"] == "pair_start"]
    assert [s["app_id"] for s in starts] == [None, "a1" * 16]
    assert starts[1]["argv"][:5] == ["pair", "--host", "192.0.2.31", "--port", "9500"]
    assert "--port" not in starts[0]["argv"]  # 9413, its usual port


def test_a_wrong_pin_asks_again_with_the_same_pin_up(consoles, fake):
    consoles.discover()
    assert consoles.pair(STEAM)["ok"]
    assert wait_for(lambda: consoles.state()["pairing"]["stage"] == "pin")
    assert consoles.pair_pin("11112222")["ok"]
    assert wait_for(lambda: (consoles.state()["pairing"] or {}).get("wrong") and consoles.state()["pairing"]["stage"] == "pin")
    assert consoles.pair_pin("87654321")["ok"]
    assert wait_for(lambda: consoles.state()["pairing"] is None)
    assert consoles.state()["pairResult"]["ok"]
    assert len([c for c in fake() if c["kind"] == "pair_start"]) == 2


def test_too_many_tries_an_old_pin_and_a_cancel(consoles):
    consoles.discover()
    assert consoles.pair(STEAM)["ok"]
    for _ in range(3):
        assert wait_for(lambda: (consoles.state()["pairing"] or {}).get("stage") == "pin")
        consoles.pair_pin("11112222")
        assert wait_for(lambda: (consoles.state()["pairing"] or {}).get("stage") != "checking")
    assert wait_for(lambda: consoles.state()["pairing"] is None)
    assert "wrong too often" in consoles.state()["pairResult"]["text"]
    assert "run out" in paired(consoles, DESK, pin="00000000")["text"]
    assert consoles.pair(DESK)["ok"]
    assert wait_for(lambda: (consoles.state()["pairing"] or {}).get("stage") == "pin")
    assert consoles.state()["pairing"]["onScreen"] is False  # no screen there: the PIN comes from a terminal
    consoles.pair_cancel()
    assert wait_for(lambda: consoles.state()["pairing"] is None)
    assert consoles.state()["pairResult"] == {"ok": False, "text": "Not paired."}
    assert consoles.busy == ""


def test_playing_on_a_game_computer(consoles, fake):
    consoles.discover()
    assert paired(consoles, STEAM)["ok"]
    assert consoles.play(STEAM, dualsense=True)["ok"]
    assert wait_for(lambda: consoles.status == "playing"), consoles.text
    assert consoles.state()["playingName"] == "Steam-Machine"
    assert consoles.state()["game"] == "Celeste" and consoles.state()["pads"] == {"count": 1, "problem": ""}
    consoles.feed({"connected": True, "buttons": 1, "l2": 0, "r2": 0, "lx": 0, "ly": 0, "rx": 0, "ry": 0})
    assert wait_for(lambda: (90, 30, True) in consoles.rumbles)
    play = [c for c in fake() if c["kind"] == "play"][-1]
    assert (play["dualsense"], play["port"], play["retry"]) == (False, None, 20)  # an Xbox 360 pad there; port 9413
    assert play["argv"][:5] == ["play", "--host", "192.0.2.30", "--target", "gc"]
    assert consoles.standby() == {"ok": False, "text": "A game computer has no rest mode."}
    consoles.stop()
    assert wait_for(lambda: consoles.status == "idle")
    assert consoles.text == "Stopped playing on Steam-Machine."


def test_somebody_has_to_choose_and_no_controller_plugs_in(consoles):
    consoles.discover()
    assert consoles.pair(DESK)["ok"]
    assert wait_for(lambda: (consoles.state()["pairing"] or {}).get("stage") == "pin")
    consoles.pair_pin("87654321")
    assert wait_for(lambda: consoles.state()["pairing"] is None and consoles.state()["pairResult"]["ok"])
    consoles.play(DESK)
    assert wait_for(lambda: consoles.status == "playing")
    assert any("has to choose on its screen" in text for _, text in consoles.said)
    assert consoles.state()["pads"] == {"count": 0, "problem": "Linux without access to uinput"}
    assert "could not plug in a controller: Linux without access to uinput" in consoles.text


def test_a_busy_game_computer_is_taken_over_or_left(consoles, fake):
    consoles.discover()
    assert paired(consoles, GAMING_PC)["ok"]
    assert consoles.take_over()["ok"] is False
    consoles.play(GAMING_PC)
    assert wait_for(lambda: consoles.state()["busyWith"] == "Alex on MacBook")
    assert consoles.status == "connecting"
    assert consoles.take_over()["ok"]
    assert wait_for(lambda: consoles.status == "playing")
    assert [c["kind"] for c in fake()].count("take_over") == 1
    consoles.stop()
    assert wait_for(lambda: consoles.status == "idle")
    consoles.play(GAMING_PC)
    assert wait_for(lambda: consoles.state()["busyWith"])
    consoles.stop()  # leave it to the other app
    assert wait_for(lambda: consoles.status == "idle")
    assert consoles.state()["ended"] == "" and consoles.state()["busyWith"] == ""


def test_the_game_computer_ends_it(consoles):
    consoles.discover()
    assert paired(consoles, STEAM)["ok"]
    consoles.play(STEAM)
    assert wait_for(lambda: consoles.status == "playing")
    consoles.feed({"connected": True, "buttons": (1 << 15) | (1 << 13)})
    assert wait_for(lambda: consoles.status == "idle")
    assert consoles.state()["ended"] == "Steam-Machine: The game computer went to sleep."


def test_a_game_computer_not_seen_is_woken_first(consoles, fake, tmp_path):
    consoles.discover()
    assert paired(consoles, STEAM)["ok"]
    later = Consoles(find=lambda: COMMAND, folder=str(tmp_path / "data"))  # a new start: nothing found yet
    try:
        assert {r["key"]: r for r in later.state()["consoles"]}[STEAM]["state"] == "unseen"
        assert later.play(STEAM)["ok"] and later.status == "waking"
        assert wait_for(lambda: later.status == "playing"), later.text
        wake = next(c for c in fake() if c["argv"][0] == "wake")
        assert wake["argv"] == ["wake", "--target", "gc", "--host", "192.0.2.30", "--mac", "aa:bb:cc:dd:ee:01"]
        assert [c["retry"] for c in fake() if c["kind"] == "play"][-1] == 90
    finally:
        later.stop()
    assert later.wake(STEAM)["ok"]
    assert later.forget(STEAM)["text"] == "Forgotten on this computer. Pair it again to play on it."
    assert json.loads((tmp_path / "data" / "consoles.json").read_text())["app_id"] == "a1" * 16  # kept for pairing again


def test_wake_addresses_and_ids_are_cleaned():
    assert console.clean_macs(["AA-BB-CC-DD-EE-FF", "aabbccddeeff", "nope", "aa:bb:cc:dd:ee", 5]) == ["aa:bb:cc:dd:ee:ff"]
    assert console.clean_macs("aa:bb:cc:dd:ee:ff") == []
    assert console.gc_key("00112233445566778899AABBCCDDEEFF") == "gc-00112233445566778899aabbccddeeff"
    assert console.gc_key("7f3a9c01") == "" and console.gc_key("") == "" and console.gc_key("../" * 11) == ""
    assert (console.clean_port("9413"), console.clean_port(0), console.clean_port(70000), console.clean_port("x")) == (9413, 0, 0, 0)


def test_the_pairing_api(fake, tmp_path, monkeypatch):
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
    for path in ("/api/console/pair", "/api/console/pair-pin", "/api/console/pair-cancel", "/api/console/take-over"):
        assert client.post(path, json={}, environ_base=local).status_code == 403
        assert client.post(path, json={}, environ_base={"REMOTE_ADDR": "192.168.1.50"},
                           headers={"X-CryptoPad": core.token}).status_code == 403
    post("/api/console/find", {})
    assert post("/api/console/pair", {"key": GAMING_PC}).json["ok"]
    assert wait_for(lambda: (client.get("/api/state", environ_base=local).json["console"]["pairing"] or {}).get("stage") == "pin")
    assert post("/api/console/pair-pin", {"pin": "87654321"}).json["ok"]
    assert wait_for(lambda: client.get("/api/state", environ_base=local).json["console"]["pairResult"])
    state = client.get("/api/state", environ_base=local).json["console"]
    assert state["pairResult"]["ok"] and "5e5e5e5e" not in json.dumps(state)
    assert post("/api/console/play", {"key": GAMING_PC}).json["ok"]
    assert wait_for(lambda: client.get("/api/state", environ_base=local).json["console"]["busyWith"])
    assert post("/api/console/take-over", {}).json["ok"]
    assert wait_for(lambda: c.status == "playing")
    assert post("/api/console/stop", {}).json["ok"]
    assert wait_for(lambda: c.status == "idle")


def test_a_game_computer_with_its_screen_off(consoles, monkeypatch):
    consoles.discover()
    assert paired(consoles, STEAM)["ok"]
    monkeypatch.setenv("FAKE_PAD_SCREEN_OFF", "1")
    consoles.play(STEAM)
    assert wait_for(lambda: consoles.status == "idle" and consoles.session is None)
    assert consoles.state()["ended"] == ("Steam-Machine: The game computer's screen sharing did not start: its screen is off. "
                                         + console.SCREEN_ON)
    assert ("warn", "Remote Play (cannot_share): The system's screen sharing said no.") in consoles.said


def test_a_mac_that_hears_nothing(consoles, monkeypatch):
    monkeypatch.setenv("FAKE_PAD_FILTERED", "1")
    r = consoles.discover()
    assert not r["ok"] and r["localNetwork"] and r["text"].endswith(console.LOCAL_NETWORK)
    monkeypatch.delenv("FAKE_PAD_FILTERED")
    monkeypatch.setattr(console, "_system", lambda: "darwin")
    r = consoles.discover(host="192.0.2.99")  # nothing there, no warning: on a Mac the hint anyway
    assert r["text"].endswith(console.LOCAL_NETWORK) and not r["localNetwork"]
    assert console.explain("no_answer", "It does not answer.") == "It does not answer. " + console.LOCAL_NETWORK
    monkeypatch.setattr(console, "_system", lambda: "linux")
    assert console.explain("no_answer", "It does not answer.") == "It does not answer."
    assert "Local Network" not in consoles.discover(host="192.0.2.99")["text"]
