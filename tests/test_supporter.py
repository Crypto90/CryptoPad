import time

from cryptopad import keys as project_keys
from cryptopad.supporter import check_key

from .helpers import KeyPair


def test_valid_key():
    k = KeyPair()
    got = check_key(k.supporter_key(), k.public)
    assert got["valid"] and got["state"] == "valid"
    assert got["id"] == "0123456789abcdef"
    assert got["until"]


def test_expired_key():
    k = KeyPair()
    got = check_key(k.supporter_key(expires=int(time.time()) - 10), k.public)
    assert not got["valid"] and got["state"] == "expired"


def test_key_of_somebody_else():
    k = KeyPair()
    got = check_key(KeyPair().supporter_key(), k.public)
    assert got["state"] == "invalid"


def test_garbage_and_empty():
    k = KeyPair()
    assert check_key("", k.public)["state"] == "none"
    assert check_key("psrpt-s1.abc", k.public)["state"] == "invalid"
    assert check_key("hello", k.public)["state"] == "invalid"
    assert check_key("psrpt-s1." + "A" * 300, k.public)["state"] == "invalid"


def test_payload_must_be_exact():
    k = KeyPair()
    import json
    from .helpers import b64u
    payload = json.dumps({"v": 1, "id": "0123456789abcdef", "exp": int(time.time()) + 999}).encode()  # spaces
    key = "psrpt-s1." + b64u(payload) + "." + b64u(k.private.sign(payload))
    assert check_key(key, k.public)["state"] == "invalid"


def test_no_public_key():
    assert check_key("psrpt-s1.x.y", "")["state"] == "unavailable"


def test_project_keys_are_well_formed():
    import base64
    for text in (project_keys.SKIN_PUBLIC_KEY, project_keys.SUPPORTER_PUBLIC_KEY):
        assert len(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))) == 32
