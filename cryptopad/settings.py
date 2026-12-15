"""CryptoPad's settings: one JSON file in the user's data folder, written whole each time."""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import threading

from . import VERSION, keys, paths

#: The free colours, for everybody: each controller in its own real colours (the folders of their
#: pictures), named as they are. The PS5 controller has fourteen, the PS4 fifteen, the Xbox seventeen.
COLOURS = (
    "PS5", "PS5 (30th anniversary)", "PS5 (black)", "PS5 (chroma indigo)", "PS5 (chroma pearl)",
    "PS5 (chroma teal)", "PS5 (cobalt blue)", "PS5 (cosmic red)", "PS5 (galactic purple)",
    "PS5 (gray camouflage)", "PS5 (nova pink)", "PS5 (starlight blue)", "PS5 (sterling silver)",
    "PS5 (volcanic red)",
)
#: The PS4's and the Xbox's colours drawn from another one's pictures (by ControlTogether's
#: scripts/padcolours/make.py, the same pictures in both apps): their folder holds only the pictures
#: they change, the others are those of the one they are drawn from (DRAWN_FROM).
DS4_DRAWN = (
    "PS4 (gold)", "PS4 (silver)", "PS4 (rose gold)", "PS4 (midnight blue)", "PS4 (steel black)",
    "PS4 (titanium blue)", "PS4 (electric purple)", "PS4 (sunset orange)", "PS4 (green camouflage)",
    "PS4 (crystal)",
)
XB_DRAWN = (
    "Xbox (pulse red)", "Xbox (shock blue)", "Xbox (electric volt)", "Xbox (deep pink)",
    "Xbox (velocity green)", "Xbox (astral purple)", "Xbox (stellar shift)", "Xbox (mineral camo)",
    "Xbox (arctic camo)", "Xbox (elite series 2)", "Xbox (elite core white)", "Xbox (elite core red)",
    "Xbox (elite core blue)",
)
DRAWN_FROM = {**{f: "PS4 (blue)" for f in DS4_DRAWN}, **{f: "Xbox (white)" for f in XB_DRAWN}}
DS4_COLOURS = ("PS4", "PS4 (white)", "PS4 (blue)", "PS4 (red)", "PS4 (dracula)") + DS4_DRAWN
XB_COLOURS = ("Xbox", "Xbox (white)", "Xbox (blue)", "Xbox (dracula)") + XB_DRAWN
SHAPE_COLOURS = {"ds": COLOURS, "ds4": DS4_COLOURS, "xb": XB_COLOURS}
SHAPES = ("", "ds", "ds4", "xb")  # "" Automatic: the controller you hold

#: Until a PS4 or Xbox colour is picked, that controller shows the one of its own colours nearest
#: to the PS5 colour (as ControlTogether draws a player's colour on those controllers). A PS4 or Xbox
#: colour this version doesn't know (a newer CryptoPad's) counts as not picked in the settings file, so
#: the nearest one is drawn; in an overlay address it is left out, and your own colour is drawn.
NEAREST = {
    "PS5": ("PS4 (white)", "Xbox (white)"),
    "PS5 (30th anniversary)": ("PS4 (silver)", "Xbox (white)"),
    "PS5 (black)": ("PS4", "Xbox"),
    "PS5 (chroma indigo)": ("PS4 (electric purple)", "Xbox (astral purple)"),
    "PS5 (chroma pearl)": ("PS4 (white)", "Xbox (white)"),
    "PS5 (chroma teal)": ("PS4 (blue)", "Xbox (blue)"),
    "PS5 (cobalt blue)": ("PS4 (blue)", "Xbox (shock blue)"),
    "PS5 (cosmic red)": ("PS4 (red)", "Xbox (pulse red)"),
    "PS5 (galactic purple)": ("PS4 (electric purple)", "Xbox (astral purple)"),
    "PS5 (gray camouflage)": ("PS4 (steel black)", "Xbox (mineral camo)"),
    "PS5 (nova pink)": ("PS4 (rose gold)", "Xbox (deep pink)"),
    "PS5 (starlight blue)": ("PS4 (crystal)", "Xbox (blue)"),
    "PS5 (sterling silver)": ("PS4 (silver)", "Xbox (white)"),
    "PS5 (volcanic red)": ("PS4 (red)", "Xbox (pulse red)"),
}

#: CryptoPad 0.2.x's twelve skins: each becomes its controller shape and that controller's colour
#: (the same pictures), and a PS5 colour near it for when another controller is drawn.
OLD_TEMPLATES = {
    "PS5": ("ds", "PS5", "PS5"),
    "PS5 (black)": ("ds", "PS5 (black)", "PS5 (black)"),
    "PS5 (cosmic red)": ("ds", "PS5 (cosmic red)", "PS5 (cosmic red)"),
    "PS4": ("ds4", "PS5 (black)", "PS4"),
    "PS4 (blue)": ("ds4", "PS5 (cobalt blue)", "PS4 (blue)"),
    "PS4 (dracula)": ("ds4", "PS5 (galactic purple)", "PS4 (dracula)"),
    "PS4 (red)": ("ds4", "PS5 (cosmic red)", "PS4 (red)"),
    "PS4 (white)": ("ds4", "PS5", "PS4 (white)"),
    "Xbox": ("xb", "PS5 (black)", "Xbox"),
    "Xbox (blue)": ("xb", "PS5 (cobalt blue)", "Xbox (blue)"),
    "Xbox (dracula)": ("xb", "PS5 (galactic purple)", "Xbox (dracula)"),
    "Xbox (white)": ("xb", "PS5", "Xbox (white)"),
}


def colour_name(folder: str) -> str:
    """A colour's name for people: "PS5 (cosmic red)" is Cosmic Red, "PS5" White, "PS4" and "Xbox" Black."""
    if folder == "PS5":
        return "White"
    if folder in ("PS4", "Xbox"):
        return "Black"
    inner = folder[folder.find("(") + 1:folder.rfind(")")] if "(" in folder else folder
    return " ".join(w[:1].upper() + w[1:] for w in inner.split(" "))


def shape_of_colour(folder: str) -> str:
    return next((shape for shape, folders in SHAPE_COLOURS.items() if folder in folders), "")


def clean_colours(value) -> dict:
    out = {"ds": "PS5", "ds4": "", "xb": ""}
    if isinstance(value, dict):
        for shape in out:
            folder = value.get(shape)
            if isinstance(folder, str) and folder in SHAPE_COLOURS[shape]:
                out[shape] = folder
    return out


def colour_for(shape: str, colours: dict) -> tuple:
    """The colour a controller is drawn in: (folder, whether it follows the PS5 colour)."""
    colours = clean_colours(colours)
    if shape in ("ds4", "xb"):
        if colours[shape]:
            return colours[shape], False
        return NEAREST[colours["ds"]][0 if shape == "ds4" else 1], True
    return colours["ds"], False


SETTINGS_FILE = "settings.json"

#: The button sounds' level when nobody chose one, 0..100: quiet, under the game (ControlTogether's DEFAULT_VOLUME)
PRESS_VOLUME = 50


def clean_volume(value, default: int = PRESS_VOLUME) -> int:
    """A level 0..100 in steps of one; anything else the default."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return default
    return max(0, min(100, int(round(value))))


def new_owner_token() -> str:
    """32 random bytes in base64url: this installation, for the codes it redeems (as ControlTogether's)."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


def defaults() -> dict:
    return {
        "version": VERSION,
        "port": 5001,
        "shape": "",
        "look": "colours",
        "colours": {"ds": "PS5", "ds4": "", "xb": ""},
        "hide_idle": True,
        # Button sounds: the overlay plays the presses for the stream (cryptopad/web/js/presssounds.js), how loud
        "press_sounds": True,
        "press_volume": PRESS_VOLUME,
        "check_updates": True,
        "server": keys.LOOKS_URL,
        "supporter_key": "",
        "supporter_from_code": False,
        "owner": "",
        "inst_seed": "",
        "proofs": [],
        "skins_owned": [],
        "codes": [],
        "skin_credits": {},
        # Your Ko-fi e-mail (ControlTogether's docs/kofi-link.md): the address as typed here (shown
        # on this computer only), whether this installation is linked, the purchases already seen
        "kofi_email": "",
        "kofi_linked": False,
        "kofi_seen": [],
        "seen_skins": [],
        "pad_maps": {},
        "migrated_from": "",
    }


def clean_pad_maps(value) -> dict:
    """Your own buttons (Map buttons): {guid: {"name", "map": {control: binding}}}, at most 50 controllers."""
    from .gamepad import clean_map
    out = {}
    if isinstance(value, dict):
        for guid, entry in list(value.items())[-50:]:
            if isinstance(guid, str) and re.fullmatch(r"[0-9a-f]{32}", guid) and isinstance(entry, dict):
                mapped = clean_map(entry.get("map"))
                if mapped:
                    out[guid] = {"name": str(entry.get("name") or "")[:80], "map": mapped}
    return out


def clean_look(value) -> str:
    """Your look: "colours" (the free colours) or "skin:<id>"."""
    if isinstance(value, str) and value.startswith("skin:") and 3 <= len(value) - 5 <= 40:
        return value
    return "colours"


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
        self.data["colours"] = clean_colours(self.data.get("colours"))
        self.data["look"] = clean_look(self.data["look"])
        if not isinstance(self.data.get("owner"), str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", self.data["owner"]):
            self.data["owner"] = new_owner_token()
        from .ownership import installation_public, new_installation_seed
        if not installation_public(self.data.get("inst_seed") or ""):
            self.data["inst_seed"] = new_installation_seed()
        for k in ("skins_owned", "codes", "seen_skins", "proofs", "kofi_seen"):
            if not isinstance(self.data.get(k), list):
                self.data[k] = []
        if not isinstance(self.data.get("skin_credits"), dict):
            self.data["skin_credits"] = {}
        if not isinstance(self.data.get("kofi_email"), str):
            self.data["kofi_email"] = ""
        self.data["kofi_linked"] = self.data.get("kofi_linked") is True
        self.data["press_sounds"] = self.data.get("press_sounds") is not False
        self.data["press_volume"] = clean_volume(self.data.get("press_volume"))
        self.data["pad_maps"] = clean_pad_maps(self.data.get("pad_maps"))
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
            shape, colour, folder = OLD_TEMPLATES[template]
            self.data["shape"] = shape
            self.data["look"] = "colours"
            self.data["colours"] = clean_colours({"ds": colour, shape: folder})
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
