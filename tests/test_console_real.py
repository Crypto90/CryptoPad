"""The real controltogether-pad, when scripts/fetch_helper.py has put one into cryptopad/helper/ (or
CRYPTOPAD_PAD_HELPER names one): its interface as CryptoPad reads it, against 127.0.0.1 only, where no
console answers. Nothing on the network is asked. Skipped without the program."""

import json
import os
import threading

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


def test_discover_on_this_computer_finds_nothing():
    assert console.run(COMMAND, ["discover", "--host", "127.0.0.1", "--timeout-ms", "600"]) == [{"event": "done"}]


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
    assert events[-3]["reason"] == events[-2]["code"] == "session_request_failed"
    assert events[-1]["exit"] == 1
    assert (tmp_path / "pad.log").read_text().strip()
