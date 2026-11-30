"""Controller skin files: read, checked, and turned into pictures.

The format is ControlTogether's (its docs/controller-skins.md), so that the same files work in both
apps::

    "PSKN"  1 (format)  Ed25519 signature (64 bytes)  body

The body is the skin's JSON as Qt's ``qCompress()`` writes it: its length (4 bytes, big endian), then
a zlib stream. The signature is over ``"PSKN"``, the format byte and the body, with the project's
content key. A file is **signed, not encrypted**: checking it needs only the public key.

For each controller shape (``ds`` the PS5 controller, ``ds4`` the PS4 one, ``xb`` the Xbox one) the
JSON holds the drawing as pieces of SVG over one view box: ``back`` (behind the shell), ``front``
(the controller at rest), ``top`` (over everything), ``press`` (each control pressed), ``caps`` and
``capsOn`` (the stick caps, and pressed in) and ``defs`` (gradients and patterns they share).

Only a small part of SVG is allowed: shapes, groups, gradients and patterns, a list of attributes,
no text, links, images, styles or scripts. A file with anything else is refused, signed or not.
"""

from __future__ import annotations

import base64
import json
import math
import re
import zlib

from . import keys

FORMAT = 1
SHAPES = ("ds", "ds4", "xb")
#: What can be pressed, by its name in a skin.
PRESSABLE = ("l2", "r2", "l1", "r1", "touchpad", "share", "options", "up", "down", "left", "right",
             "cross", "circle", "square", "triangle", "home")
MAX_FILE = 48 * 1024
MAX_BODY = 1024 * 1024
HEADER = 4 + 1 + 64

ELEMENTS = frozenset(("path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "g",
                      "linearGradient", "radialGradient", "stop", "pattern"))
ATTRIBUTES = frozenset((
    "id", "d", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "fx", "fy", "width", "height",
    "points", "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-linecap",
    "stroke-linejoin", "stroke-dasharray", "stroke-dashoffset", "stroke-miterlimit", "opacity", "transform",
    "offset", "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "spreadMethod",
    "patternUnits", "patternContentUnits", "patternTransform", "shape-rendering"))

_VALUE = re.compile(r"[A-Za-z0-9 #().,%-]*\Z")
_REF = re.compile(r"url\(#([A-Za-z0-9_]+)\)")
_DEF = re.compile(r"<(linearGradient|radialGradient|pattern) id=\"([A-Za-z0-9_]+)\"")
_CLOSE = re.compile(r"</([A-Za-z]+)>")
_OPEN = re.compile(r"<([A-Za-z]+)")
_ATTR = re.compile(r"([A-Za-z][A-Za-z0-9-]*)=\"([^\"<>&]*)\"")
_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,38}[a-z0-9]\Z")
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\Z")

#: The pictures a controller is stacked from, bottom first.
SPRITE_ORDER = ("back", "press.l2", "press.r2", "press.l1", "press.r1", "front", "press.touchpad",
                "press.share", "press.options", "press.up", "press.down", "press.left", "press.right",
                "press.cross", "press.circle", "press.square", "press.triangle", "press.home",
                "cap0", "cap0on", "cap1", "cap1on", "top")


class SkinError(ValueError):
    """A file that is not one of the project's skins, with why."""


def check_fragment(text) -> str:
    """'' if a piece of a skin's drawing is only what skins may draw; why not otherwise."""
    if not isinstance(text, str):
        return "not text"
    stack = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in " \n\t\r":
            i += 1
            continue
        if c != "<":
            return "text in the drawing"
        close = _CLOSE.match(text, i)
        if close:
            if not stack or stack.pop() != close.group(1):
                return "a tag closed out of order"
            i = close.end()
            continue
        tag = _OPEN.match(text, i)
        if not tag or tag.group(1) not in ELEMENTS:
            return "an element skins may not have: " + (tag.group(1) if tag else text[i:i + 10])
        i = tag.end()
        while True:
            while i < n and text[i] == " ":
                i += 1
            if text.startswith("/>", i):
                i += 2
                break
            if i < n and text[i] == ">":
                stack.append(tag.group(1))
                i += 1
                break
            attr = _ATTR.match(text, i)
            if not attr:
                return "a broken attribute in " + tag.group(1)
            if attr.group(1) not in ATTRIBUTES:
                return "an attribute skins may not have: " + attr.group(1)
            value = attr.group(2)
            if not _VALUE.match(value) or "url(" in _REF.sub("", value):
                return "a value skins may not have in " + attr.group(1)
            i = attr.end()
    return "a tag left open" if stack else ""


def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def check_skin(skin) -> str:
    """'' if a skin's JSON is a skin with nothing but allowed drawing; why not otherwise."""
    if not isinstance(skin, dict):
        return "not a skin"
    if skin.get("format") != FORMAT or isinstance(skin.get("format"), bool):
        return "a skin of another format"
    if not isinstance(skin.get("id"), str) or not _ID.match(skin["id"]):
        return "no id"
    name = skin.get("name")
    if not isinstance(name, str) or not name or len(name) > 40:
        return "no name"
    version = skin.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        return "no version"
    if not isinstance(skin.get("press"), str) or not _COLOUR.match(skin["press"]):
        return "no press colour"
    shapes = skin.get("shapes")
    if not isinstance(shapes, dict):
        return "no shapes"
    for sid in SHAPES:
        sh = shapes.get(sid)
        if not isinstance(sh, dict):
            return "no " + sid + " shape"
        vb = sh.get("vb")
        if not isinstance(vb, list) or len(vb) != 4 or not all(_finite(v) for v in vb) or vb[2] <= 0 or vb[3] <= 0:
            return sid + ": no view box"
        defs = sh.get("defs")
        if not isinstance(defs, list):
            return sid + ": no defs"
        for d in defs:
            if not isinstance(d, str) or not _DEF.match(d):
                return sid + ": a def without an id"
        caps, caps_on = sh.get("caps"), sh.get("capsOn")
        if not isinstance(caps, list) or len(caps) != 2 or not isinstance(caps_on, list) or len(caps_on) != 2:
            return sid + ": no stick caps"
        sticks = sh.get("sticks")
        if (not isinstance(sticks, list) or len(sticks) != 2
                or not all(isinstance(p, list) and len(p) == 2 and all(_finite(v) for v in p) for p in sticks)):
            return sid + ": no sticks"
        travel = sh.get("travel")
        if not _finite(travel) or travel < 0 or travel > 100:
            return sid + ": no travel"
        press = sh.get("press")
        if not isinstance(press, dict):
            return sid + ": no presses"
        for pname in press:
            if pname not in PRESSABLE:
                return sid + ": a press of nothing: " + str(pname)
        pieces = [sh.get("back"), sh.get("front"), "" if "top" not in sh else sh.get("top"),
                  *defs, *caps, *caps_on, *press.values()]
        for piece in pieces:
            why = check_fragment(piece)
            if why:
                return sid + ": " + why
    return ""


def _b64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def read_skin_file(data: bytes, public_key: str = keys.SKIN_PUBLIC_KEY) -> dict:
    """A skin file's JSON if it is the project's and a skin; raises SkinError otherwise."""
    if not public_key:
        raise SkinError("this build knows no controller skins")
    if not isinstance(data, (bytes, bytearray)) or len(data) < HEADER + 6 or len(data) > MAX_FILE:
        raise SkinError("this is not a controller skin")
    data = bytes(data)
    if data[:4] != b"PSKN" or data[4] != FORMAT:
        raise SkinError("this is not a controller skin")
    body = data[HEADER:]
    length = int.from_bytes(body[:4], "big")
    if not length or length > MAX_BODY:
        raise SkinError("this is not a controller skin")
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        key = Ed25519PublicKey.from_public_bytes(_b64url(public_key))
        key.verify(data[5:HEADER], data[:5] + body)
    except InvalidSignature:
        raise SkinError("this skin was not made by the project") from None
    except ValueError:
        raise SkinError("this build knows no controller skins") from None
    try:
        unpack = zlib.decompressobj()
        out = unpack.decompress(body[4:], MAX_BODY + 1)
        if len(out) != length or unpack.unconsumed_tail:
            raise SkinError("this skin is damaged")
        skin = json.loads(out.decode("utf-8"))
    except (zlib.error, UnicodeDecodeError, json.JSONDecodeError):
        raise SkinError("this skin is damaged") from None
    why = check_skin(skin)
    if why:
        raise SkinError("this skin is damaged: " + why)
    return skin


def _body(sh: dict, name: str) -> str:
    body = ""
    if name in ("back", "front", "top"):
        body = sh.get(name, "")
    elif name.startswith("press."):
        body = sh["press"].get(name[6:], "")
    elif re.fullmatch(r"cap[01]", name):
        body = sh["caps"][int(name[3])]
    elif re.fullmatch(r"cap[01]on", name):
        body = sh["capsOn"][int(name[3])]
    return body if isinstance(body, str) else ""


def sprite_names(skin: dict, shape: str) -> list:
    """The pictures a controller of this shape is stacked from, bottom first, without empty ones."""
    sh = skin["shapes"][shape]
    return [name for name in SPRITE_ORDER if _body(sh, name)]


def _num(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return repr(v) if isinstance(v, float) else str(v)


def _svg(sh: dict, body: str) -> str:
    """An SVG document of a body with only the defs it uses (also through other defs)."""
    want = set(_REF.findall(body))
    ids = [_DEF.match(d).group(2) for d in sh["defs"]]
    changed = True
    while changed:
        changed = False
        for d, did in zip(sh["defs"], ids):
            if did in want:
                for ref in _REF.findall(d):
                    if ref not in want:
                        want.add(ref)
                        changed = True
    defs = "".join(d for d, did in zip(sh["defs"], ids) if did in want)
    vb = " ".join(_num(v) for v in sh["vb"])
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="' + vb + '"><defs>' + defs + "</defs>"
            + body + "</svg>")


def sprite_svg(skin: dict, shape: str, name: str) -> str:
    """One picture of a controller as an SVG document; '' for one this shape does not have."""
    sh = skin["shapes"].get(shape)
    if not sh:
        return ""
    body = _body(sh, name)
    return _svg(sh, body) if body else ""


def rest_svg(skin: dict, shape: str) -> str:
    """The whole controller at rest in one SVG document, for small pictures of it."""
    sh = skin["shapes"][shape]
    return _svg(sh, "".join(_body(sh, n) for n in ("back", "front", "cap0", "cap1", "top")))


def pack_body(skin: dict) -> bytes:
    """A skin's JSON in qCompress's form (for tests and tools; signing is the project's)."""
    raw = json.dumps(skin, separators=(",", ":")).encode("utf-8")
    return len(raw).to_bytes(4, "big") + zlib.compress(raw)
