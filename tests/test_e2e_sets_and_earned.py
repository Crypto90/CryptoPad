"""Matching sets and an earned skin, end to end against ControlTogether's own looks server, run locally with
throwaway keys: a set's code gives the whole set, on each friend's computer; "any 4" credits never pick a
set's skin or an earned one (the server answers 403 "set" / "earned"); a supporter has every skin but the
earned one, which a code makes yours.

Needs PHP with sodium and the server file (ControlTogether's server/looks/psrpt_looks.php, which is not part
of this repository): set CONTROLTOGETHER_LOOKS_PHP to its path. Skipped otherwise. A server from before
Kindred lists no "earned": the skin's signed file says it all the same, and the server's own 403 "earned"
is then checked only where the server knows it.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.request

import pytest

from cryptopad import keys
from cryptopad.looksserver import LooksServer, ServerError
from cryptopad.settings import Settings
from cryptopad.skins import Skins

from .helpers import KeyPair, skin

PHP_FILE = os.environ.get("CONTROLTOGETHER_LOOKS_PHP", "")
pytestmark = pytest.mark.skipif(not PHP_FILE or not shutil.which("php"), reason="needs php and CONTROLTOGETHER_LOOKS_PHP")
CODE = re.compile(r"^[2-9A-HJ-NP-Z]{4}(-[2-9A-HJ-NP-Z]{4}){3}$")

SETS = {"pair-fit": ("Pair Fit", ["golden-hour", "blue-hour"]),
        "four-kind": ("Four Kind", ["ace-spades", "ace-hearts", "ace-clubs", "ace-diamonds"])}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    root = tmp_path_factory.mktemp("looks-sets")
    web, looks = root / "web", root / "looks"
    web.mkdir()
    looks.mkdir()
    skin_keys, supporter_keys = KeyPair(), KeyPair()
    shutil.copy(PHP_FILE, web / "psrpt_looks.php")
    (looks / "looks.json").write_text(json.dumps({"looks": [
        {"id": "out-look", "name": "Out Look", "version": 1, "from": "2020-01-03", "kofi": "aaaa1111"}]}))
    (looks / "out-look.psrptpack").write_bytes(b"pack")
    listed = [{"id": "walnut", "name": "Walnut", "version": 1, "family": "classic", "kofi": "cccc3333"},
              {"id": "kindred", "name": "Kindred", "version": 1, "family": "friends", "earned": True, "kofi": "9999zzzz"}]
    for set_id, (name, members) in SETS.items():
        listed += [{"id": m, "name": m.replace("-", " ").title(), "version": 1, "family": "matching", "set": set_id}
                   for m in members]
    (looks / "skins.json").write_text(json.dumps({"skins": listed, "sets": [
        {"id": "pair-fit", "name": "Pair Fit", "of": 2, "kofi": "dddd4444", "about": "Two skies cut as one jigsaw."},
        {"id": "four-kind", "name": "Four Kind", "of": 4, "kofi": "gggg7777"}]}))
    for s in listed:
        drawn = skin(s["id"], s["name"])
        if s.get("earned"):
            drawn["earned"] = True  # as the project signs Kindred's file
        (looks / (s["id"] + ".psrptskin")).write_bytes(skin_keys.sign_skin(drawn))

    env = {**os.environ, "PSRPT_LOOKS_DIR": str(looks), "PSRPT_SUPPORTER_PUBKEY": supporter_keys.public}
    config = {"PSRPT_LOOKS_DIR": str(looks), "PSRPT_SUPPORTER_PUBKEY": supporter_keys.public}
    proof_pub = ""
    made = subprocess.run(["php", str(web / "psrpt_looks.php"), "proofkey", str(root / "proof.key")],
                          capture_output=True, text=True, env=env)
    if made.returncode == 0 and "PSRPT_PROOF_PUBKEY" in made.stdout:
        proof_pub = made.stdout.split("):", 1)[1].split()[0]
        config["PSRPT_LOOKS_PROOF_KEY"] = str(root / "proof.key")
    (web / "psrpt_looks.config.php").write_text(
        "<?php return [" + ", ".join(f"'{k}' => {json.dumps(v)}" for k, v in config.items()) + "];\n")

    def issue(*what):
        out = subprocess.run(["php", str(web / "psrpt_looks.php"), "issue", "order-" + str(time.time()), *what],
                             capture_output=True, text=True, env=env, check=True)
        return [line.strip() for line in out.stdout.splitlines() if CODE.match(line.strip())]

    port = free_port()
    proc = subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t", str(web)], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/psrpt_looks.php"
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "?v=1", timeout=1).read()
            break
        except OSError:
            time.sleep(0.1)
    listing = json.loads(urllib.request.urlopen(url + "?v=1", timeout=5).read())
    knows_earned = any(s.get("earned") is True for s in listing.get("skins", []))
    yield {"url": url, "skin_keys": skin_keys, "supporter_keys": supporter_keys, "issue": issue,
           "proof_pub": proof_pub, "knows_earned": knows_earned}
    proc.terminate()
    proc.wait(timeout=5)


@pytest.fixture
def make(server, tmp_path, monkeypatch):
    def build(name="one"):
        monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / name))
        s = Skins(Settings(), folder=str(tmp_path / name / "skins"), skin_key=server["skin_keys"].public,
                  supporter_key=server["supporter_keys"].public, server=LooksServer(server["url"]),
                  proof_key=server["proof_pub"], proofs_needed_from=0)
        s.refresh(wait=True)
        return s
    return build


def item(s, sid):
    return next(i for i in s.state()["skins"] if i["id"] == sid)


def test_the_sets_as_the_server_lists_them(make):
    s = make()
    assert not s.problem, s.problem
    golden, ace = item(s, "golden-hour"), item(s, "ace-clubs")
    assert (golden["family"], golden["set"], golden["setName"], golden["setOf"]) == ("matching", "pair-fit", "Pair Fit", 2)
    assert golden["kofiUrl"] == keys.kofi_item("dddd4444")  # the set's item, a code for each friend
    assert (ace["setOf"], ace["kofiUrl"]) == (4, keys.kofi_item("gggg7777"))
    kindred = item(s, "kindred")
    assert (kindred["family"], kindred["earned"], kindred["kofiUrl"], kindred["owned"]) == ("friends", True, "", False)
    assert s.skin("kindred")["earned"] is True  # its signed file


def test_a_set_code_gives_the_whole_set_to_each_friend(server, make):
    codes = server["issue"]("set:pair-fit")
    assert len(codes) == 2
    mine, theirs = make("me"), make("friend")
    got = mine.redeem(codes[0])
    assert got["ok"] and "Golden Hour" in got["text"] and "Blue Hour" in got["text"] and "(the set Pair Fit)" in got["text"], got
    assert mine.owned("golden-hour") and mine.owned("blue-hour") and not mine.owned("ace-spades")
    assert theirs.redeem(codes[1])["ok"]
    assert theirs.owned("golden-hour") and theirs.owned("blue-hour")
    # The set of four: four codes, each the whole set
    four = server["issue"]("set:four-kind")
    assert len(four) == 4
    other = make("third")
    assert other.redeem(four[2])["ok"]
    assert all(other.owned(m) for m in SETS["four-kind"][1])


def test_any_four_never_picks_a_set_or_earned_skin(server, make):
    s = make()
    code = server["issue"]("credits:2")[0]
    assert s.redeem(code)["ok"]
    # CryptoPad refuses first, as the server would
    assert s.choose(code[-4:], "golden-hour")["code"] == "set"
    assert s.choose(code[-4:], "kindred")["code"] == "earned"
    # And the server itself
    with pytest.raises(ServerError) as refused:
        s.server.post("choose", code=code, owner=s.settings.get("owner"), skin="blue-hour", inst=s.inst())
    assert refused.value.status == 403 and refused.value.body.get("code") == "set"
    if server["knows_earned"]:
        with pytest.raises(ServerError) as refused:
            s.server.post("choose", code=code, owner=s.settings.get("owner"), skin="kindred", inst=s.inst())
        assert refused.value.status == 403 and refused.value.body.get("code") == "earned"
    # The credits stay for a skin that can be chosen
    assert s.choose(code[-4:], "walnut")["ok"] and s.owned("walnut")
    assert s.state()["credits"] == [{"code": code[-4:], "left": 1}]


def test_a_supporter_has_every_skin_but_kindred_which_a_code_brings(server, make):
    s = make()
    assert s.set_supporter_key(server["supporter_keys"].supporter_key())["ok"]
    assert s.owned("golden-hour") and s.owned("ace-diamonds") and s.owned("walnut")
    assert not s.owned("kindred") and item(s, "kindred")["owned"] is False
    # Earned: a code (or the proof it brings) that covers it
    code = server["issue"]("skin:kindred")[0]
    assert s.redeem(code)["ok"]
    assert s.owned("kindred") and item(s, "kindred")["bought"]
    if server["proof_pub"]:
        assert "kindred" in s.proven()
