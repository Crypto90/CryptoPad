"""Supporter keys: checked with the project's public key alone, without asking anybody.

The same keys as ControlTogether's (its coplay/include/coplay/supporter.h)::

    psrpt-s1.<base64url payload>.<base64url signature>

The payload is exactly ``{"v":1,"id":"<16 hex>","exp":<Unix seconds>}``, the signature Ed25519 over
the payload's bytes. A key is valid while now < exp. A supporter has every controller skin.
"""

from __future__ import annotations

import base64
import binascii
import datetime
import re
import time

from . import keys

PREFIX = "psrpt-s1."
MAX_TEXT = 200
_PAYLOAD = re.compile(rb'\{"v":1,"id":"([0-9a-f]{16})","exp":([1-9][0-9]{0,11})\}\Z')
_B64 = re.compile(r"[A-Za-z0-9_-]+\Z")


def _b64url(text: str) -> bytes | None:
    if not text or not _B64.match(text):
        return None
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        return None


def check_key(text: str, public_key: str = keys.SUPPORTER_PUBLIC_KEY, now: float | None = None) -> dict:
    """What a key is: {"state": none|valid|expired|invalid|unavailable, "valid", "id", "expires", "until", "text"}."""
    text = (text or "").strip()
    out = {"state": "none", "valid": False, "id": "", "expires": 0, "until": "", "text": ""}
    pub = _b64url(public_key) if public_key else None
    if pub is None or len(pub) != 32:
        out.update(state="unavailable", text="This build of CryptoPad knows no supporter keys.")
        return out
    if not text:
        return out
    invalid = dict(state="invalid", text="This is not a supporter key of the project. Check that it was copied whole.")
    if len(text) > MAX_TEXT or not text.startswith(PREFIX):
        out.update(invalid)
        return out
    parts = text[len(PREFIX):].split(".")
    if len(parts) != 2:
        out.update(invalid)
        return out
    payload, sig = _b64url(parts[0]), _b64url(parts[1])
    m = _PAYLOAD.match(payload) if payload is not None else None
    if m is None or sig is None or len(sig) != 64:
        out.update(invalid)
        return out
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(sig, payload)
    except InvalidSignature:
        out.update(invalid)
        return out
    expires = int(m.group(2))
    until = datetime.datetime.fromtimestamp(expires, datetime.timezone.utc).date().isoformat()
    out.update(id=m.group(1).decode(), expires=expires, until=until)
    if expires <= (time.time() if now is None else now):
        out.update(state="expired", text=f"This key ran out on {until}. A new one comes with your next support.")
        return out
    out.update(state="valid", valid=True, text=f"Thank you! You are a supporter until {until}: every skin is yours, but Kindred, which is earned with friends.")
    return out


def is_valid(text: str, public_key: str = keys.SUPPORTER_PUBLIC_KEY) -> bool:
    return check_key(text, public_key)["valid"]
