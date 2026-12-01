"""CryptoPad against ControlTogether's own looks server, run locally with throwaway keys.

Needs PHP with sodium and the server file (ControlTogether's server/looks/psrpt_looks.php, which is
not part of this repository): set CONTROLTOGETHER_LOOKS_PHP to its path. Skipped otherwise.
"""

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request

import pytest

from cryptopad.looksserver import LooksServer
from cryptopad.settings import Settings
from cryptopad.skins import Skins

from .helpers import KeyPair, skin

PHP_FILE = os.environ.get("CONTROLTOGETHER_LOOKS_PHP", "")
pytestmark = pytest.mark.skipif(not PHP_FILE or not shutil.which("php"), reason="needs php and CONTROLTOGETHER_LOOKS_PHP")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    root = tmp_path_factory.mktemp("looks")
    web, looks = root / "web", root / "looks"
    web.mkdir()
    looks.mkdir()
    skin_keys, supporter_keys = KeyPair(), KeyPair()
    shutil.copy(PHP_FILE, web / "psrpt_looks.php")
    (web / "psrpt_looks.config.php").write_text(
        "<?php return ['PSRPT_LOOKS_DIR' => " + json.dumps(str(looks)) + ", 'PSRPT_SUPPORTER_PUBKEY' => '"
        + supporter_keys.public + "'];\n")
    (looks / "looks.json").write_text(json.dumps({"looks": [
        {"id": "out-look", "name": "Out Look", "version": 1, "from": "2020-01-06", "kofi": "aaaa1111"},
        {"id": "later-look", "name": "Later Look", "version": 1, "from": "2099-01-05", "hint": "Not yet."},
    ]}))
    for look in ("out-look", "later-look"):
        (looks / (look + ".psrptpack")).write_bytes(b"pack")
    (looks / "skins.json").write_text(json.dumps({"skins": [
        {"id": "look-skin", "name": "Look Skin", "version": 1, "family": "look", "look": "out-look", "kofi": "bbbb2222"},
        {"id": "classic-one", "name": "Classic One", "version": 2, "family": "classic", "from": "2020-01-01"},
        {"id": "own-later", "name": "Own Later", "version": 1, "family": "own", "from": "2099-01-01"},
        {"id": "later-skin", "name": "Later Skin", "version": 1, "family": "look", "look": "later-look"},
        {"id": "forged", "name": "Forged", "version": 1, "family": "own"},
    ]}))
    for sid, name, version in (("look-skin", "Look Skin", 1), ("classic-one", "Classic One", 2),
                               ("own-later", "Own Later", 1), ("later-skin", "Later Skin", 1)):
        (looks / (sid + ".psrptskin")).write_bytes(skin_keys.sign_skin(skin(sid, name, version)))
    # A file signed by somebody else: listed by the server, refused by CryptoPad
    (looks / "forged.psrptskin").write_bytes(KeyPair().sign_skin(skin("forged", "Forged")))

    env = {**os.environ, "PSRPT_LOOKS_DIR": str(looks), "PSRPT_SUPPORTER_PUBKEY": supporter_keys.public}

    # The proof key, as the user makes it on the server (a server from before proofs has none)
    proof_pub = ""
    made = subprocess.run(["php", str(web / "psrpt_looks.php"), "proofkey", str(root / "proof.key")],
                          capture_output=True, text=True, env=env)
    if made.returncode == 0 and "PSRPT_PROOF_PUBKEY" in made.stdout:
        proof_pub = made.stdout.split("):", 1)[1].split()[0]
        (web / "psrpt_looks.config.php").write_text(
            "<?php return ['PSRPT_LOOKS_DIR' => " + json.dumps(str(looks)) + ", 'PSRPT_SUPPORTER_PUBKEY' => '"
            + supporter_keys.public + "', 'PSRPT_LOOKS_PROOF_KEY' => " + json.dumps(str(root / "proof.key")) + "];\n")

    def issue(*what):
        out = subprocess.run(["php", str(web / "psrpt_looks.php"), "issue", "order-" + str(time.time()), *what],
                             capture_output=True, text=True, env=env, check=True)
        return out.stdout.strip().splitlines()[0].strip()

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
    yield {"url": url, "skin_keys": skin_keys, "supporter_keys": supporter_keys, "issue": issue, "proof_pub": proof_pub}
    proc.terminate()
    proc.wait(timeout=5)


@pytest.fixture
def skins(server, tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    settings = Settings()
    return Skins(settings, folder=str(tmp_path / "skins"), skin_key=server["skin_keys"].public,
                 supporter_key=server["supporter_keys"].public, server=LooksServer(server["url"]),
                 proof_key=server["proof_pub"], proofs_needed_from=0)


def test_only_what_is_out_and_signed(skins):
    skins.refresh(wait=True)
    listed = {i["id"] for i in skins.items}
    assert listed == {"look-skin", "classic-one", "forged"}  # nothing before its day or its look's
    assert skins.skin("look-skin")["name"] == "Look Skin"
    assert skins.skin("classic-one")["version"] == 2
    assert skins.skin("forged") is None  # signed by another key
    assert "not made by the project" in skins.problem
    look_skin = next(i for i in skins.items if i["id"] == "look-skin")
    assert look_skin["lookKofi"] == "aaaa1111" and look_skin["kofi"] == "bbbb2222"
    assert not skins.owned("look-skin")


def test_a_bought_skin(server, skins):
    skins.refresh(wait=True)
    code = server["issue"]("skin:classic-one")
    result = skins.redeem(code.lower().replace("-", " "))
    assert result["ok"], result
    assert skins.owned("classic-one") and not skins.owned("look-skin")
    assert skins.settings.get("codes") == [code]
    # A code for a look's skin bought with its look: the same flow
    both = server["issue"]("out-look", "skin:look-skin")
    assert skins.redeem(both)["ok"]
    assert skins.owned("look-skin")


def test_any_four_of_your_choice(server, skins):
    skins.refresh(wait=True)
    code = server["issue"]("credits:2")
    assert skins.redeem(code)["ok"]
    state = skins.state()
    assert state["credits"] == [{"code": code[-4:], "left": 2}]
    assert skins.choose(code[-4:], "look-skin")["ok"]
    assert skins.owned("look-skin")
    assert skins.state()["credits"] == [{"code": code[-4:], "left": 1}]
    # Choosing it twice is refused by the server; the credit stays
    again = skins.choose(code[-4:], "look-skin")
    assert not again["ok"]
    assert skins.state()["credits"][0]["left"] == 1


def test_a_code_has_its_places(server, tmp_path, monkeypatch):
    # Six installations since 2026-12 (ControlTogether and CryptoPad take one each per computer); three before
    code = server["issue"]("skin:classic-one")
    answers = []
    for n in range(7):
        monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / f"pc{n}"))
        s = Skins(Settings(), folder=str(tmp_path / f"pc{n}" / "skins"), skin_key=server["skin_keys"].public,
                  supporter_key=server["supporter_keys"].public, server=LooksServer(server["url"]))
        answers.append(s.redeem(code))
        if not answers[-1]["ok"]:
            break
    places = len(answers) - 1
    assert places in (3, 6) and all(a["ok"] for a in answers[:-1]) and not answers[-1]["ok"]
    assert answers[-1]["code"] == "full" and f"{places} computers" in answers[-1]["text"]


def test_release_gives_the_place_back(server, skins):
    code = server["issue"]("skin:classic-one")
    assert skins.redeem(code)["ok"]
    assert skins.release()["ok"]
    assert not skins.owned("classic-one")
    assert skins.settings.get("codes") == []


def test_supporter_has_every_skin(server, skins):
    skins.refresh(wait=True)
    assert skins.set_supporter_key(server["supporter_keys"].supporter_key())["ok"]
    assert skins.owned("look-skin") and skins.owned("classic-one")
    # A key of anybody else is not taken
    assert not skins.set_supporter_key(KeyPair().supporter_key())["ok"]


# ------------------------------------------------------------------ ownership proofs (a server with a proof key)

def _proofs(server):
    if not server["proof_pub"]:
        pytest.skip("this looks server gives out no ownership proofs")


def test_a_bought_skin_comes_with_its_proof(server, skins):
    _proofs(server)
    skins.refresh(wait=True)
    code = server["issue"]("skin:classic-one")
    assert skins.redeem(code)["ok"]
    assert skins.settings.get("proofs"), "the redeem answer carries proofs"
    assert skins.proven() == {"classic-one"}
    assert skins.owned("classic-one")
    # Written into the settings file by hand: no longer a skin of yours
    skins.settings.update(skins_owned=skins.settings.get("skins_owned") + ["look-skin"])
    assert not skins.owned("look-skin")


def test_proofs_are_fetched_again_by_the_token(server, skins):
    _proofs(server)
    code = server["issue"]("skin:classic-one")
    assert skins.redeem(code)["ok"]
    skins.settings.update(proofs=[], codes=[code])
    skins._sync_proofs()
    assert skins.proven() == {"classic-one"}


def test_choosing_brings_the_new_proof(server, skins):
    _proofs(server)
    skins.refresh(wait=True)
    code = server["issue"]("credits:1")
    assert skins.redeem(code)["ok"]
    assert skins.choose(code[-4:], "look-skin")["ok"]
    assert "look-skin" in skins.proven()


def test_a_copied_token_gets_no_proofs(server, skins, tmp_path, monkeypatch):
    _proofs(server)
    code = server["issue"]("skin:classic-one")
    assert skins.redeem(code)["ok"]
    # Another installation key with the same owner token (a settings file copied, its key made anew)
    from cryptopad.ownership import new_installation_seed
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path / "copy"))
    copy = Skins(Settings(), folder=str(tmp_path / "copy" / "skins"), skin_key=server["skin_keys"].public,
                 supporter_key=server["supporter_keys"].public, server=LooksServer(server["url"]),
                 proof_key=server["proof_pub"], proofs_needed_from=0)
    copy.settings.update(owner=skins.settings.get("owner"), inst_seed=new_installation_seed(), codes=[code],
                         skins_owned=["classic-one"])
    copy._sync_proofs()
    assert copy.settings.get("proofs") == [] and not copy.owned("classic-one")


def test_release_takes_the_proofs_away(server, skins):
    _proofs(server)
    code = server["issue"]("skin:classic-one")
    assert skins.redeem(code)["ok"] and skins.proven()
    assert skins.release()["ok"]
    assert skins.settings.get("proofs") == [] and not skins.owned("classic-one")
