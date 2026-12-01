"""The real controltogether-pad, when scripts/fetch_helper.py has put one into cryptopad/helper/ (or
CRYPTOPAD_PAD_HELPER names one): its interface as CryptoPad reads it, against 127.0.0.1 only, where no
console answers. Nothing on the network is asked. Skipped without the program."""

import json
import os
import threading
import time

import pytest

from cryptopad import console

COMMAND = None if (os.environ.get("CRYPTOPAD_PAD_HELPER") or "").endswith(".py") else console.find_helper()
VERSION = console.check_version(COMMAND) if COMMAND else {"state": "missing"}
pytestmark = pytest.mark.skipif(VERSION["state"] != "ok", reason="no controltogether-pad that runs here")
KEYS = {"regist_key": "63343561356532660000000000000000", "rp_key": "00112233445566778899aabbccddeeff",
        "server_mac": "a1b2c3d4e5f6", "rp_key_type": 2}


def test_its_version_speaks_protocol_1():
    events = console.run(COMMAND, ["--version"])
    assert events[0]["event"] == "version" and events[0]["protocol"] == console.PROTOCOL
    assert "gc" in events[0].get("targets", [])


def test_discover_on_this_computer_finds_nothing():
    events = console.run(COMMAND, ["discover", "--host", "127.0.0.1", "--timeout-ms", "600"])
    # On a Mac the helper may add a Local Network privacy warning before it finishes; nothing answers.
    assert all(e.get("code") == "local_network" for e in events if e.get("event") == "warning")
    assert [e for e in events if e.get("event") != "warning"] == [{"event": "done"}]


def test_a_wrong_first_line_and_a_failed_registration():
    with pytest.raises(console.HelperError) as e:
        console.run(COMMAND, ["wake", "--host", "127.0.0.1", "--target", "ps5"], secret={"regist_key": "nope"})
    assert e.value.code == "bad_input"
    with pytest.raises(console.HelperError) as e:
        console.run(COMMAND, ["register", "--host", "127.0.0.1", "--target", "ps5"],
                    secret={"pin": 12345678, "account_id": "AQAAAAAAAAA"}, timeout=90)
    assert e.value.code == "register_failed"


def test_a_session_nobody_answers_ends_with_quit_then_error(tmp_path):
    events, done = [], threading.Event()

    def on_event(event):
        events.append(event)
        if event["event"] == "ended":
            done.set()

    session = console.PlaySession(COMMAND, "127.0.0.1", "ps5", KEYS, True, on_event, retry=0,
                                  log_path=str(tmp_path / "pad.log"))
    session.send({"connected": True, "buttons": 1, "l2": 255})
    session._write("not json")
    assert done.wait(30), events
    kinds = [e["event"] for e in events]
    assert kinds[0] == "connecting" and kinds[-3:] == ["quit", "error", "ended"], json.dumps(events)
    # The real controltogether-pad reports whichever fits: a refused TCP connection to a console
    # that is off is "connection_refused"; a reachable console that declines is "session_request_failed".
    assert events[-3]["reason"] == events[-2]["code"]
    assert events[-2]["code"] in ("session_request_failed", "connection_refused")
    assert events[-1]["exit"] == 1
    assert (tmp_path / "pad.log").read_text().strip()


# Game computers, on 127.0.0.1 only. Not wake --target gc: its magic packets go to the network's broadcast addresses.
GC_KEYS = {"app_id": "a1" * 16, "pair_key": "5e" * 32}


def test_pair_where_no_game_computer_answers():
    with pytest.raises(console.HelperError) as e:
        console.run(COMMAND, ["pair", "--host", "127.0.0.1"], timeout=60)
    assert e.value.code == "no_answer"
    with pytest.raises(console.HelperError) as e:
        console.run(COMMAND, ["pair", "--host", "127.0.0.1", "--app-id", "zz"])
    assert e.value.code == "bad_arguments"


def test_the_panels_pairing_where_no_game_computer_answers(tmp_path):
    c = console.Consoles(find=lambda: COMMAND, folder=str(tmp_path))
    key = "gc-" + "00" * 16
    c.found[key] = {"host": "127.0.0.1", "port": 9413, "name": "Loopback", "target": "gc", "id": "00" * 16, "kind": "pc",
                    "system": "linux", "version": "", "state": "ready", "busy_with": "", "game": "", "wake": []}
    assert c.pair(key)["ok"]
    deadline = time.monotonic() + 60
    while c.state()["pairing"] and time.monotonic() < deadline:
        time.sleep(0.1)
    result = c.state()["pairResult"]
    assert not result["ok"] and result["text"].startswith("Loopback does not answer. Is its game computer service running")


def test_a_game_computer_session_nobody_answers(tmp_path):
    events, done = [], threading.Event()

    def on_event(event):
        events.append(event)
        if event["event"] == "ended":
            done.set()

    session = console.PlaySession(COMMAND, "127.0.0.1", "gc", GC_KEYS, False, on_event, retry=0,
                                  log_path=str(tmp_path / "pad.log"), port=9413)
    session.send({"connected": True, "buttons": 1})
    session.command({"cmd": "standby"})  # nothing for a game computer: a warning, and it goes on
    assert done.wait(60), events
    kinds = [e["event"] for e in events]
    assert kinds[0] == "connecting" and kinds[-3:] == ["quit", "error", "ended"], json.dumps(events)
    assert events[-3]["reason"] == events[-2]["code"] == "no_answer" and events[-1]["exit"] == 1
