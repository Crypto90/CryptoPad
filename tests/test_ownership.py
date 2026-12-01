import time

import pytest

from cryptopad import ownership
from cryptopad.ownership import check_proof, installation_public, issue_proof, new_installation_seed, to_b64url
from cryptopad.settings import Settings
from cryptopad.skins import Skins

# ControlTogether's test vector (PHP sodium): the proof key from the seed 0x07 x 32, inst = b64url(0x09 x 32)
VECTOR_PUB = "6kpsY-KcUgq-9VB7Ey7F-ZVHdq6-vnuSQh7qaRRG0iw"
VECTOR_INST = to_b64url(bytes([9]) * 32)
VECTOR_PROOF = ("psrpt-o1.eyJ2IjoxLCJpbnN0IjoiQ1FrSkNRa0pDUWtKQ1FrSkNRa0pDUWtKQ1FrSkNRa0pDUWtKQ1FrSkNRayIsIml0ZW0iOiJza2lu"
                "OndhbG51dCIsImlhdCI6MTcwMDAwMDAwMCwiZXhwIjoxNzMxNTM2MDAwfQ.voWQRjpJRremlWgPfCz2nqrr-TnPICwEsPxyzyMbkmr8HFmbZBIO"
                "xLPe1_yfqwSaUsdq83OeBeVgwfxWG19oBw")
SEED = bytes([7]) * 32


def test_controltogethers_vector():
    got = check_proof(VECTOR_PROOF, VECTOR_PUB, 1700000001)
    assert got["state"] == "valid"
    assert (got["inst"], got["kind"], got["id"], got["iat"], got["exp"]) == (VECTOR_INST, "skin", "walnut", 1700000000, 1731536000)
    assert check_proof(VECTOR_PROOF, VECTOR_PUB, 1731536000)["state"] == "expired"
    # The same proof made here, byte for byte
    assert issue_proof(SEED, VECTOR_INST, "skin:walnut", 1700000000, 1731536000) == VECTOR_PROOF
    assert installation_public(to_b64url(SEED)) == VECTOR_PUB


def test_another_key_and_changes():
    other = installation_public(new_installation_seed())
    assert check_proof(VECTOR_PROOF, other, 1700000001)["state"] == "bad"
    payload, sig = VECTOR_PROOF[len("psrpt-o1."):].split(".")
    changed = "psrpt-o1." + to_b64url(ownership._b64url(payload).replace(b"walnut", b"wolnut")) + "." + sig
    assert check_proof(changed, VECTOR_PUB, 1700000001)["state"] == "bad"
    assert check_proof("", VECTOR_PUB, 0)["state"] == "malformed"
    assert check_proof(VECTOR_PROOF, "", 0)["state"] == "unavailable"


@pytest.mark.parametrize("payload", [
    '{"v":1,"inst":"%s","item":"skin:walnut","iat":01,"exp":2}',       # a leading zero
    '{"v":2,"inst":"%s","item":"skin:walnut","iat":1,"exp":2}',        # another version
    '{"v":1,"inst":"%s","item":"skin:Walnut","iat":1,"exp":2}',        # not an id
    '{"v":1,"inst":"%s","item":"scene:walnut","iat":1,"exp":2}',       # not skin or look
    '{"v":1, "inst":"%s","item":"skin:walnut","iat":1,"exp":2}',       # not as the server writes it
    '{"v":1,"inst":"%s","item":"skin:walnut","iat":1,"exp":2,"x":1}',  # more than it
])
def test_only_the_servers_payload(payload):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    raw = (payload % VECTOR_INST).encode()
    text = "psrpt-o1." + to_b64url(raw) + "." + to_b64url(Ed25519PrivateKey.from_private_bytes(SEED).sign(raw))
    assert check_proof(text, VECTOR_PUB, 0)["state"] == "malformed"


def test_looks_are_read_too():
    text = issue_proof(SEED, VECTOR_INST, "look:neon-night", 10, 20)
    got = check_proof(text, VECTOR_PUB, 15)
    assert (got["state"], got["kind"], got["id"]) == ("valid", "look", "neon-night")


class NoServer:
    def catalogue(self):
        raise AssertionError("no network here")


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))

    def build(proof_key=VECTOR_PUB, needed_from=0):
        return Skins(Settings(), folder=str(tmp_path / "skins"), server=NoServer(), proof_key=proof_key,
                     proofs_needed_from=needed_from)
    return build


def test_an_installation_has_its_own_key(make):
    s = make()
    assert len(s.inst()) == 43
    assert Settings().get("inst_seed") == s.settings.get("inst_seed")  # kept


def test_ownership_by_proofs(make):
    s = make()
    now = int(time.time())
    mine = issue_proof(SEED, s.inst(), "skin:night-drive", now, now + 365 * 86400)
    theirs = issue_proof(SEED, installation_public(new_installation_seed()), "skin:walnut", now, now + 86400)
    old = issue_proof(SEED, s.inst(), "skin:ember-glow", now - 400 * 86400, now - 35 * 86400)
    s.settings.update(proofs=[mine, theirs, old], skins_owned=["forged-iron"])
    assert s.owned("night-drive")
    assert not s.owned("walnut")        # another installation's proof
    assert not s.owned("ember-glow")    # run out
    assert not s.owned("forged-iron")   # only in the settings file: no longer counts once proofs are needed


def test_the_list_counts_until_the_day_and_without_a_key(make):
    s = make(needed_from=int(time.time()) + 86400)
    s.settings.update(skins_owned=["forged-iron"])
    assert s.owned("forged-iron")
    assert make(proof_key="").owned("forged-iron")


def test_answers_replace_the_proofs_only_when_they_carry_some(make):
    s = make()
    now = int(time.time())
    first = issue_proof(SEED, s.inst(), "skin:night-drive", now, now + 86400)
    s._take_answer("ABCD-EFGH-JKMN-PQRS", {"skins": [], "proofs": [first]})
    assert s.settings.get("proofs") == [first]
    s._take_answer("ABCD-EFGH-JKMN-PQRS", {"skins": []})
    s._take_answer("ABCD-EFGH-JKMN-PQRS", {"skins": [], "proofs": []})
    assert s.settings.get("proofs") == [first]
    s._take_answer("ABCD-EFGH-JKMN-PQRS", {"skins": [], "proofs": ["not a proof", 5]})
    assert s.settings.get("proofs") == [first]


def test_the_built_in_key_is_the_servers(tmp_path, monkeypatch):
    from cryptopad import keys
    from cryptopad.ownership import _b64url
    # The looks server's proof key (gamernova.net, 2026-12-01), as ControlTogether's PSRPT_PROOF_PUBKEY
    assert keys.PROOF_PUBLIC_KEY == "V7VsVnK8372km23so04DALe9uieXZ3P4zrjNAjwaL2w"
    assert len(_b64url(keys.PROOF_PUBLIC_KEY)) == 32
    assert keys.PROOFS_NEEDED_FROM == 1803859200  # 2027-03-01 00:00 UTC
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    s = Skins(Settings(), folder=str(tmp_path / "skins"), server=NoServer())
    assert s.proof_key == keys.PROOF_PUBLIC_KEY
    # A proof from another key (the test vector's) is not one of the server's
    now = int(time.time())
    s.settings.update(proofs=[issue_proof(SEED, s.inst(), "skin:night-drive", now, now + 86400)])
    assert "night-drive" not in s.proven()


class OldServer:
    """The looks server before proofs: it knows no action=proof."""
    def __init__(self):
        self.asked = []

    def post(self, action, **fields):
        from cryptopad.looksserver import ServerError
        self.asked.append(action)
        raise ServerError("unknown action", 400, {"ok": False, "error": "unknown action"})


def test_a_server_without_proofs_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    said = []
    server = OldServer()
    s = Skins(Settings(), folder=str(tmp_path / "skins"), server=server, log=lambda text, level="info": said.append(level),
              proofs_needed_from=int(time.time()) + 86400)  # the built-in key, before its day
    s.settings.update(codes=["ABCD-EFGH-JKMN-PQRS"], skins_owned=["forged-iron"])
    s._sync_proofs()
    assert server.asked == ["proof"]
    assert "warn" not in said and s.settings.get("proofs") == []
    assert s.owned("forged-iron")  # the list from 0.3.0 still counts
