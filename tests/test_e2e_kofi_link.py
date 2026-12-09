"""Your Ko-fi e-mail, linked (ControlTogether's docs/kofi-link.md): CryptoPad against ControlTogether's
own looks server, run locally with throwaway keys and a mailer that writes to a file.

Needs PHP with sodium and the server file (ControlTogether's server/looks/psrpt_looks.php, from the
version with link, purchases and use): set CONTROLTOGETHER_LOOKS_PHP to its path. Skipped otherwise.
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
    mail_log = root / "mail.log"
    (web / "psrpt_looks.config.php").write_text(
        "<?php return ['PSRPT_LOOKS_DIR' => " + json.dumps(str(looks)) + ", 'PSRPT_SUPPORTER_PUBKEY' => '"
        + supporter_keys.public + "', 'PSRPT_LOOKS_MAIL_KEY' => 'test-mark-key', "
        + "'PSRPT_LOOKS_MAILER' => function (string $to, string $subject, string $text): bool { "
        + "return file_put_contents(" + json.dumps(str(mail_log)) + ", json_encode(['to' => $to, 'text' => $text]) . \"\\n\", FILE_APPEND) !== false; }];\n")
    (looks / "looks.json").write_text(json.dumps({"looks": [
        {"id": "out-look", "name": "Out Look", "version": 1, "from": "2020-01-06", "kofi": "aaaa1111"},
    ]}))
    (looks / "out-look.psrptpack").write_bytes(b"pack")
    (looks / "skins.json").write_text(json.dumps({"skins": [
        {"id": "look-skin", "name": "Look Skin", "version": 1, "family": "look", "look": "out-look", "kofi": "bbbb2222"},
        {"id": "classic-one", "name": "Classic One", "version": 1, "family": "classic", "from": "2020-01-01"},
    ]}))
    for sid, name in (("look-skin", "Look Skin"), ("classic-one", "Classic One")):
        (looks / (sid + ".psrptskin")).write_bytes(skin_keys.sign_skin(skin(sid, name, 1)))
    env = {**os.environ, "PSRPT_LOOKS_DIR": str(looks), "PSRPT_SUPPORTER_PUBKEY": supporter_keys.public}

    def issue(address, *what):
        out = subprocess.run(["php", str(web / "psrpt_looks.php"), "issue", "order-" + str(time.time()), *what],
                             capture_output=True, text=True, env=env, check=True)
        code = out.stdout.strip().splitlines()[0].strip()
        # The order's address, as the shop's webhook marks it
        subprocess.run(["php", str(web / "psrpt_looks.php"), "mail", code, address], capture_output=True, text=True, env=env, check=True)
        return code

    def mails(wait=1.5):
        # The server answers before it sends (the same answer whatever it finds): the mail comes a moment later
        end = time.time() + wait
        while not mail_log.exists() and time.time() < end:
            time.sleep(0.05)
        if not mail_log.exists():
            return []
        got = [json.loads(line) for line in mail_log.read_text().splitlines() if line.strip()]
        mail_log.unlink()
        return got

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
    yield {"url": url, "skin_keys": skin_keys, "supporter_keys": supporter_keys, "issue": issue, "mails": mails}
    proc.terminate()
    proc.wait(timeout=5)


@pytest.fixture
def skins(server, tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    settings = Settings()
    return Skins(settings, folder=str(tmp_path / "skins"), skin_key=server["skin_keys"].public,
                 supporter_key=server["supporter_keys"].public, server=LooksServer(server["url"]),
                 proof_key="", proofs_needed_from=2**62)


def number_in(mail):
    m = re.search(r"\b([0-9]{6})\b", mail.get("text", ""))
    return m.group(1) if m else ""


def test_linking_lists_and_uses_purchases_without_codes(server, skins):
    skins.refresh(wait=True)
    one = server["issue"]("buyer@example.com", "skin:classic-one")
    four = server["issue"]("buyer@example.com", "credits:2")
    server["mails"](0)
    assert not skins.link("not an address")["ok"]
    said = skins.link(" Buyer@Example.com ")
    assert said["ok"], said
    assert skins.kofi_state()["waiting"]
    sent = server["mails"]()
    assert len(sent) == 1 and sent[0]["to"] == "Buyer@Example.com"
    wrong = skins.link_confirm("000000" if number_in(sent[0]) != "000000" else "111111")
    assert not wrong["ok"] and skins.kofi_state()["waiting"]
    done = skins.link_confirm(number_in(sent[0]))
    assert done["ok"], done
    state = skins.kofi_state()
    assert state["linked"] and not state["waiting"] and state["email"] == "Buyer@Example.com"
    names = sorted(p["name"] for p in state["purchases"])
    assert names == ["Any 2 controller skins", "Classic One"]
    # What was there before linking is not new; nothing is used yet; no code anywhere
    assert all(not p["isNew"] and p["canUse"] and p["state"] == "Not used yet" for p in state["purchases"])
    assert one not in json.dumps(state) and four not in json.dumps(state)
    # Used here, without its code
    ref_one = next(p["ref"] for p in state["purchases"] if p["name"] == "Classic One")
    used = skins.use(ref_one)
    assert used["ok"], used
    assert skins.owned("classic-one")
    assert next(p for p in skins.kofi_state()["purchases"] if p["ref"] == ref_one)["state"] == "Yours here"
    # Any two: chosen by the purchase's ref, as there is no code here
    ref_four = next(p["ref"] for p in skins.kofi_state()["purchases"] if p["name"].startswith("Any"))
    assert skins.use(ref_four)["ok"]
    credit = skins.state()["credits"][0]
    chosen = skins.choose(credit["code"], "look-skin")
    assert chosen["ok"], chosen
    assert skins.owned("look-skin")
    # Something new bought with the address shows up by itself, as new
    server["issue"]("buyer@example.com", "out-look", "skin:look-skin")
    skins._sync_purchases()
    state = skins.kofi_state()
    assert state["new"] == 1 and len(state["purchases"]) == 3
    skins.seen_purchases()
    assert skins.kofi_state()["new"] == 0
    # Unlinked: nothing listed; what is used stays
    assert skins.unlink()["ok"]
    assert not skins.kofi_state()["linked"] and skins.kofi_state()["purchases"] == []
    assert skins.owned("classic-one")


def test_another_address_bought_nothing(server, skins):
    server["mails"](0)
    said = skins.link("nobody@example.org")
    assert said["ok"]  # the same answer whatever the address bought
    assert server["mails"]() == []
    assert not skins.link_confirm("123456")["ok"]
