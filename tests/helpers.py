"""Throwaway keys and skins for the tests. Never the project's keys: those stay with the project."""

import base64
import json
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cryptopad.skinfile import FORMAT, HEADER, pack_body


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class KeyPair:
    def __init__(self):
        self.private = Ed25519PrivateKey.generate()
        raw = self.private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.public = b64u(raw)

    def sign_skin(self, skin: dict) -> bytes:
        body = pack_body(skin)
        head = b"PSKN" + bytes([FORMAT])
        signature = self.private.sign(head + body)
        out = head + signature + body
        assert len(out) > HEADER
        return out

    def supporter_key(self, ident: str = "0123456789abcdef", expires: int | None = None) -> str:
        exp = int(time.time()) + 30 * 86400 if expires is None else expires
        payload = json.dumps({"v": 1, "id": ident, "exp": exp}, separators=(",", ":")).encode()
        return "psrpt-s1." + b64u(payload) + "." + b64u(self.private.sign(payload))


def shape(colour: str = "#336699") -> dict:
    return {
        "vb": [0, 0, 800, 600],
        "defs": ['<linearGradient id="g0"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="' + colour + '"/></linearGradient>',
                 '<pattern id="p0" width="10" height="10" patternUnits="userSpaceOnUse"><rect width="5" height="5" fill="url(#g0)"/></pattern>'],
        "back": '<rect x="10" y="10" width="780" height="580" rx="40" fill="#111111"/>',
        "front": '<path d="M100 100 L700 100 L700 500 L100 500 Z" fill="url(#p0)"/>',
        "top": "",
        "press": {"cross": '<circle cx="600" cy="400" r="20" fill="#ff0000"/>',
                  "l2": '<rect x="100" y="0" width="100" height="60" fill="#00ff00"/>'},
        "caps": ['<circle cx="300" cy="380" r="40" fill="#222222"/>', '<circle cx="500" cy="380" r="40" fill="#222222"/>'],
        "capsOn": ['<circle cx="300" cy="380" r="36" fill="#444444"/>', '<circle cx="500" cy="380" r="36" fill="#444444"/>'],
        "sticks": [[300, 380], [500, 380]],
        "travel": 20,
    }


def skin(skin_id: str = "test-skin", name: str = "Test Skin", version: int = 1) -> dict:
    return {"format": 1, "id": skin_id, "name": name, "version": version, "family": "own", "look": "",
            "licence": "test", "press": "#00f2ff",
            "shapes": {"ds": shape(), "ds4": shape("#aa3300"), "xb": shape("#00aa33")}}
