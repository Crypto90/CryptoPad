"""The client of ControlTogether's looks server (its server/looks/psrpt_looks.php).

CryptoPad asks it what ControlTogether asks: the skins that are out and their files (to anybody),
and with this installation's own token what a Ko-fi code holds (redeem, choose), a membership's
next supporter key (renew), and to give a computer's places back (release). Like the app it sends no
Origin header, so the server needs no change for CryptoPad.
"""

from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request

from . import VERSION

TIMEOUT = 20
MAX_JSON = 2 * 1024 * 1024
MAX_SKIN = 64 * 1024


class ServerError(Exception):
    def __init__(self, message: str, status: int = 0, body: dict | None = None):
        super().__init__(message)
        self.status = status
        self.body = body or {}


def _context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:  # pragma: no cover - certifi is a dependency
        return ssl.create_default_context()


class LooksServer:
    def __init__(self, url: str):
        self.url = url
        self.headers = {"User-Agent": "CryptoPad/" + VERSION}
        self.ctx = _context()

    def _open(self, request, limit):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=self.ctx) as r:
                return r.status, r.read(limit + 1)
        except urllib.error.HTTPError as e:
            return e.code, e.read(limit + 1)
        except (urllib.error.URLError, OSError, ValueError) as e:
            reason = getattr(e, "reason", e)
            raise ServerError(f"the skins server cannot be reached ({reason})") from None

    def _json(self, status: int, raw: bytes) -> dict:
        try:
            body = json.loads(raw[:MAX_JSON].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ServerError(f"the skins server gave no answer (HTTP {status})", status) from None
        if not isinstance(body, dict):
            raise ServerError(f"the skins server gave no answer (HTTP {status})", status)
        if status != 200 or not body.get("ok"):
            raise ServerError(str(body.get("error") or f"HTTP {status}"), status, body)
        return body

    def catalogue(self) -> dict:
        """The looks and skins that are out today, and the next look's tease."""
        url = self.url + "?" + urllib.parse.urlencode({"v": "1"})
        status, raw = self._open(urllib.request.Request(url, headers=self.headers), MAX_JSON)
        return self._json(status, raw)

    def skin_file(self, skin_id: str) -> bytes:
        url = self.url + "?" + urllib.parse.urlencode({"v": "1", "skin": skin_id})
        status, raw = self._open(urllib.request.Request(url, headers=self.headers), MAX_SKIN)
        if status != 200:
            raise ServerError(f"the skin {skin_id} could not be fetched (HTTP {status})", status)
        if len(raw) > MAX_SKIN:
            raise ServerError(f"the skin {skin_id} is too large", status)
        return raw

    def post(self, action: str, **fields) -> dict:
        data = urllib.parse.urlencode({"v": "1", "action": action, **fields}).encode()
        request = urllib.request.Request(self.url, data=data, headers={
            **self.headers, "Content-Type": "application/x-www-form-urlencoded"})
        status, raw = self._open(request, MAX_JSON)
        return self._json(status, raw)
