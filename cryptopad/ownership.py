"""Ownership proofs: that this installation owns a skin bought on Ko-fi, signed by the looks server.

The same proofs as ControlTogether's (its coplay/include/coplay/ownership.h)::

    psrpt-o1.<payload, base64url>.<Ed25519 signature of the payload, base64url>
    payload: {"v":1,"inst":"<installation key>","item":"skin:<id>"|"look:<id>","iat":<unix>,"exp":<unix>}

The looks server signs one for each skin and look an installation owns, with a key that signs
nothing else, and hands them out with every redeem, choose and move (and action=proof). A proof
names the installation's own public key: each installation makes its key pair once and keeps it.
CryptoPad checks proofs offline with the public key built into it (keys.PROOF_PUBLIC_KEY), so that
what it shows in OBS no longer follows a list anybody could edit in its settings file.
"""

from __future__ import annotations

import base64
import binascii
import re

PREFIX = "psrpt-o1."
MAX_TEXT = 400
#: Exactly the payload the server writes (psrpt_looks_proofs()); anything else is not a proof of this version.
_PAYLOAD = re.compile(rb'\{"v":1,"inst":"([A-Za-z0-9_-]{43})","item":"(skin|look):([a-z0-9-]{1,64})",'
                      rb'"iat":(0|[1-9][0-9]{0,11}),"exp":(0|[1-9][0-9]{0,11})\}\Z')
_B64 = re.compile(r"[A-Za-z0-9_-]+\Z")


def _b64url(text: str) -> bytes | None:
    if not text or not _B64.match(text):
        return None
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        return None


def to_b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def check_proof(text, public_key: str, now: float) -> dict:
    """What a proof says and whether it holds: {"state": valid|expired|bad|malformed|unavailable, ...}.

    "inst", "kind", "id", "iat", "exp" come with it once it is well-formed and signed (also expired).
    """
    pub = _b64url(public_key) if public_key else None
    if pub is None or len(pub) != 32:
        return {"state": "unavailable"}
    if not isinstance(text, str) or len(text) > MAX_TEXT or not text.startswith(PREFIX):
        return {"state": "malformed"}
    parts = text[len(PREFIX):].split(".")
    if len(parts) != 2:
        return {"state": "malformed"}
    payload, sig = _b64url(parts[0]), _b64url(parts[1])
    m = _PAYLOAD.match(payload) if payload is not None else None
    if m is None or sig is None or len(sig) != 64:
        return {"state": "malformed"}
    inst_raw = _b64url(m.group(1).decode())
    if inst_raw is None or len(inst_raw) != 32:
        return {"state": "malformed"}
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(sig, payload)
    except InvalidSignature:
        return {"state": "bad"}
    out = {"inst": m.group(1).decode(), "kind": m.group(2).decode(), "id": m.group(3).decode(),
           "iat": int(m.group(4)), "exp": int(m.group(5))}
    out["state"] = "expired" if now >= out["exp"] else "valid"
    return out


# ------------------------------------------------------------------ this installation's key

def new_installation_seed() -> str:
    """A new installation key pair's secret seed (32 bytes, base64url), made once."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    raw = Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                                     serialization.NoEncryption())
    return to_b64url(raw)


def installation_public(seed: str) -> str:
    """The public half of an installation key (base64url, 43 characters), or '' for a broken seed."""
    raw = _b64url(seed or "")
    if raw is None or len(raw) != 32:
        return ""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    pub = Ed25519PrivateKey.from_private_bytes(raw).public_key()
    return to_b64url(pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def issue_proof(proof_seed: bytes, inst: str, item: str, iat: int, exp: int) -> str:
    """A proof signed with a proof key's secret seed: for tests and for whoever checks the server's work."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    payload = ('{"v":1,"inst":"%s","item":"%s","iat":%d,"exp":%d}' % (inst, item, iat, exp)).encode()
    sig = Ed25519PrivateKey.from_private_bytes(proof_seed).sign(payload)
    return PREFIX + to_b64url(payload) + "." + to_b64url(sig)
