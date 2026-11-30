"""CryptoPad's settings: one JSON file in the user's data folder, written whole each time."""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import threading

from . import VERSION, keys, paths

#: The free colours, for everybody: the PS5 controller in fourteen colours (the folders of their
#: pictures). On the PS4 and the Xbox controller each is drawn in the nearest of their own.
COLOURS = (
    "PS5", "PS5 (30th anniversary)", "PS5 (black)", "PS5 (chroma indigo)", "PS5 (chroma pearl)",
    "PS5 (chroma teal)", "PS5 (cobalt blue)", "PS5 (cosmic red)", "PS5 (galactic purple)",
    "PS5 (gray camouflage)", "PS5 (nova pink)", "PS5 (starlight blue)", "PS5 (sterling silver)",
    "PS5 (volcanic red)",
)
SHAPES = ("", "ds", "ds4", "xb")  # "" Automatic: the controller you hold

#: CryptoPad 0.2.x's twelve skins: each becomes its controller shape and the free colour drawn
#: with the same pictures on it, so that an OBS scene looks the same after the update.
OLD_TEMPLATES = {
    "PS5": ("ds", "PS5"),
    "PS5 (black)": ("ds", "PS5 (black)"),
    "PS5 (cosmic red)": ("ds", "PS5 (cosmic red)"),
    "PS4": ("ds4", "PS5 (black)"),
    "PS4 (blue)": ("ds4", "PS5 (cobalt blue)"),
    "PS4 (dracula)": ("ds4", "PS5 (galactic purple)"),
    "PS4 (red)": ("ds4", "PS5 (cosmic red)"),
    "PS4 (white)": ("ds4", "PS5"),
    "Xbox": ("xb", "PS5 (black)"),
    "Xbox (blue)": ("xb", "PS5 (cobalt blue)"),
    "Xbox (dracula)": ("xb", "PS5 (galactic purple)"),
    "Xbox (white)": ("xb", "PS5"),
}

SETTINGS_FILE = "settings.json"


def new_owner_token() -> str:
    """32 random bytes in base64url: this installation, for the codes it redeems (as ControlTogether's)."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def defaults() -> dict:
    return {
        "version": VERSION,
        "port": 5001,
        "shape": "",
        "look": "colour:PS5",
        "hide_idle": True,
        "check_updates": True,
        "server": keys.LOOKS_URL,
        "supporter_key": "",
        "supporter_from_code": False,
        "owner": "",
        "skins_owned": [],
        "codes": [],
        "skin_credits": {},
        "seen_skins": [],
        "migrated_from": "",
    }


def clean_look(value) -> str:
    if isinstance(value, str):
        if value.startswith("colour:") and value[7:] in COLOURS:
            return value
        if value.startswith("skin:") and 3 <= len(value) - 5 <= 40:
            return value
    return "colour:PS5"


class Settings:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(paths.data_dir(), SETTINGS_FILE)
        self.lock = threading.RLock()
        self.data = defaults()
        self._load()

    # -------------------------------------------------------------- reading and writing

    def _load(self):
        loaded = None
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
            except (OSError, ValueError):
                loaded = None
        if isinstance(loaded, dict):
            for k in self.data:
                if k in loaded and k != "version":
                    self.data[k] = loaded[k]
        else:
            self._migrate()
        self.data["shape"] = self.data["shape"] if self.data["shape"] in SHAPES else ""
        self.data["look"] = clean_look(self.data["look"])
        if not isinstance(self.data.get("owner"), str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", self.data["owner"]):
            self.data["owner"] = new_owner_token()
        for k in ("skins_owned", "codes", "seen_skins"):
            if not isinstance(self.data.get(k), list):
                self.data[k] = []
        if not isinstance(self.data.get("skin_credits"), dict):
            self.data["skin_credits"] = {}
        try:
            self.data["port"] = max(1024, min(65535, int(self.data.get("port", 5001))))
        except (TypeError, ValueError):
            self.data["port"] = 5001
        self.save()

    def _migrate(self):
        """Takes over CryptoPad 0.2.x's skin and port, once."""
        for legacy in paths.legacy_settings_files():
            try:
                with open(legacy, "r", encoding="utf-8") as f:
                    old = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(old, dict):
                self._take_old(old.get("template"), old.get("port"), legacy)
                return
        last = os.path.join(paths.program_dir(), ".last_template")
        try:
            with open(last, "r", encoding="utf-8") as f:
                self._take_old(f.read().strip(), None, last)
        except OSError:
            pass

    def _take_old(self, template, port, source):
        if template in OLD_TEMPLATES:
            shape, colour = OLD_TEMPLATES[template]
            self.data["shape"] = shape
            self.data["look"] = "colour:" + colour
        if isinstance(port, int) and 1024 <= port <= 65535:
            self.data["port"] = port
        self.data["migrated_from"] = source

    def save(self) -> bool:
        with self.lock:
            self.data["version"] = VERSION
            tmp = self.path + ".tmp"
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2)
                os.replace(tmp, self.path)
                return True
            except OSError:
                return False

    def get(self, key):
        with self.lock:
            value = self.data.get(key)
            return list(value) if isinstance(value, list) else dict(value) if isinstance(value, dict) else value

    def update(self, **changes) -> None:
        with self.lock:
            self.data.update(changes)
            self.save()
