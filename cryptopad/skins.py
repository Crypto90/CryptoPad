"""The skins that are out, kept on this computer, and what of them is yours.

As ControlTogether's app does (its gui/src/liveskins.cpp): the looks server lists the skins that are
out today; their files are fetched, checked (signature and drawing) and kept, so that your skin works
also without the internet. A new skin appears by itself on its day: the server lists nothing of a
skin before its look is out. Ahead of that day only the next look's skin's tease travels (a blur of
colour of 9 x 7 pixels), never its name or file.

A skin is yours while you have a valid supporter key, or for good once a Ko-fi code that covers it
was redeemed here. Codes, keys and the "any 4" choices are the same as ControlTogether's: one
purchase works in both apps.

Two kinds are had only one way, as in ControlTogether (its docs/controller-skins.md):
- Matching skins come in sets ("set" on each skin, "sets" in the list: for two or four friends): a set's
  Ko-fi item gives a code for each friend, every code the whole set. Never sold on their own, never
  chosen with "any 4" credits (the server answers 403 "set"); included for supporters as any skin.
- An earned skin (Kindred, "earned": true in the list and in its signed file) is never sold and never
  a supporter's by the key: only a code or proof that covers it makes it yours (the server answers
  choose with 403 "earned").
"""

from __future__ import annotations

import base64
import datetime
import json
import os
import re
import struct
import threading
import time

from . import keys, ownership, paths, supporter
from .looksserver import LooksServer, ServerError
from .skinfile import SkinError, read_skin_file

_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}\Z")
_REF = re.compile(r"[0-9a-f]{16}\Z")  # a purchase linked by e-mail: the first 16 hex digits of its code's hash
_KOFI = re.compile(r"[a-z0-9]{1,40}\Z")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
_CODE_CHARS = re.compile(r"[2-9A-HJ-NP-Z]{16}\Z")
_FILE = re.compile(r"([a-z0-9][a-z0-9-]{0,39})-v([0-9]{1,6})\.psrptskin\Z")
FAMILIES = ("look", "friends", "matching", "classic", "own")
REFRESH_EVERY = 6 * 3600
RENEW_AHEAD = 5 * 86400


def clean_code(text: str) -> str | None:
    """A Ko-fi code as the server writes it (XXXX-XXXX-XXXX-XXXX), or None."""
    if not isinstance(text, str) or len(text) > 64:
        return None
    plain = re.sub(r"[\s-]+", "", text).upper()
    if not _CODE_CHARS.match(plain):
        return None
    return "-".join(plain[i:i + 4] for i in range(0, 16, 4))


def tease_data_url(b64: str) -> str:
    """A tease (base64 of a PNG of at most 12 x 7 pixels and 2 KB) as a data: address, or ''."""
    try:
        raw = base64.b64decode(b64, validate=True)
    except (ValueError, TypeError):
        return ""
    if len(raw) > 2048 or raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        return ""
    w, h = struct.unpack(">II", raw[16:24])
    if not (0 < w <= 12 and 0 < h <= 7):
        return ""
    return "data:image/png;base64," + base64.b64encode(raw).decode()


def _today() -> datetime.date:
    return datetime.datetime.now(datetime.timezone.utc).date()


class Skins:
    def __init__(self, settings, folder: str | None = None, skin_key: str = keys.SKIN_PUBLIC_KEY,
                 supporter_key: str = keys.SUPPORTER_PUBLIC_KEY, server: LooksServer | None = None,
                 proof_key: str = keys.PROOF_PUBLIC_KEY, proofs_needed_from: int = keys.PROOFS_NEEDED_FROM,
                 log=None):
        self.settings = settings
        self.folder = folder or os.path.join(paths.data_dir(), "skins")
        self.skin_key = skin_key
        self.supporter_pub = supporter_key
        self.proof_key = proof_key
        self.proofs_needed_from = proofs_needed_from
        self._proof_cache = {}  # proof text -> what check_proof said of it (signature checked once)
        self.server = server or LooksServer(settings.get("server") or keys.LOOKS_URL)
        self.log = log or (lambda text, level="info": None)
        self.lock = threading.RLock()
        self.listeners = []
        self.items = []         # the skins that are out, as the server last listed them
        self.next = None        # the next look's skin's tease: {"from", "hint", "tease"}
        self.files = {}         # id -> {"version", "skin"}
        self.problem = ""
        self.fetching = 0
        self.fetched_at = 0.0
        self.busy = ""          # what a purchase action is doing now
        self.look_names = {}    # look id -> its name, from the list
        self.purchases = []     # the linked address's purchases (link_confirm, purchases), never a code
        self.kofi_waiting = False  # a number went to the address: the next is to type it
        self._load_kept()

    # -------------------------------------------------------------- change notes

    def on_change(self, callback):
        self.listeners.append(callback)

    def _changed(self):
        for callback in list(self.listeners):
            try:
                callback()
            except Exception:  # noqa: BLE001 - a listener never stops the others
                pass

    # -------------------------------------------------------------- kept on this computer

    def _load_kept(self):
        try:
            with open(os.path.join(self.folder, "list.json"), "r", encoding="utf-8") as f:
                kept = json.load(f)
            if isinstance(kept, dict):
                self.items = [i for i in kept.get("skins", []) if isinstance(i, dict) and _ID.match(str(i.get("id", "")))]
                self.next = kept.get("next") if isinstance(kept.get("next"), dict) else None
                self.fetched_at = float(kept.get("fetched", 0) or 0)
        except (OSError, ValueError, TypeError):
            pass
        try:
            names = os.listdir(self.folder)
        except OSError:
            names = []
        for name in names:
            m = _FILE.match(name)
            if not m:
                continue
            path = os.path.join(self.folder, name)
            try:
                if os.path.getsize(path) > 64 * 1024:
                    continue
                with open(path, "rb") as f:
                    skin = read_skin_file(f.read(), self.skin_key)
            except (OSError, SkinError):
                continue
            if skin["id"] == m.group(1):
                self.files[skin["id"]] = {"version": int(m.group(2)), "skin": skin}

    def _keep_list(self):
        os.makedirs(self.folder, exist_ok=True)
        tmp = os.path.join(self.folder, "list.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"skins": self.items, "next": self.next, "fetched": self.fetched_at}, f)
        os.replace(tmp, os.path.join(self.folder, "list.json"))

    # -------------------------------------------------------------- what is yours

    def supporter_status(self) -> dict:
        return supporter.check_key(self.settings.get("supporter_key") or "", self.supporter_pub)

    def inst(self) -> str:
        """This installation's public key, sent with redeem, choose, move and proof."""
        return ownership.installation_public(self.settings.get("inst_seed") or "")

    def proofs_needed(self) -> bool:
        """Whether only proofs count (a build with a proof key, from its day on)."""
        return bool(self.proof_key) and time.time() >= self.proofs_needed_from

    def proven(self) -> set:
        """The skins this installation's valid proofs name: signed by the proof key, for its own key, not run out."""
        if not self.proof_key:
            return set()
        mine = self.inst()
        now = time.time()
        out = set()
        for text in self.settings.get("proofs") or []:
            got = self._proof_cache.get(text)
            if got is None:
                got = ownership.check_proof(text, self.proof_key, now)
                self._proof_cache[text] = got
            if got.get("state") in ("valid", "expired") and got.get("kind") == "skin" and got.get("inst") == mine \
                    and now < got.get("exp", 0):
                out.add(got["id"])
        return out

    def bought(self, skin_id: str) -> bool:
        """Yours for good: a proof names it (or, while the list still counts, the list from 0.3.0 does)."""
        if skin_id in self.proven():
            return True
        return not self.proofs_needed() and skin_id in (self.settings.get("skins_owned") or [])

    def earned(self, skin_id: str) -> bool:
        """An earned skin (Kindred): the list or its signed file says so. Never a supporter's by the key."""
        with self.lock:
            entry = self.files.get(skin_id)
            if entry and entry["skin"].get("earned") is True:
                return True
            return any(i["id"] == skin_id and i.get("earned") is True for i in self.items)

    def in_set(self, skin_id: str) -> str:
        """The set of matching skins this one belongs to ('' none): it comes only with its set."""
        with self.lock:
            return next((i.get("set") or "" for i in self.items if i["id"] == skin_id), "")

    def owned(self, skin_id: str) -> bool:
        return (self.supporter_status()["valid"] and not self.earned(skin_id)) or self.bought(skin_id)

    def skin(self, skin_id: str):
        with self.lock:
            entry = self.files.get(skin_id)
            return entry["skin"] if entry else None

    def listed(self, skin_id: str) -> bool:
        with self.lock:
            return any(i["id"] == skin_id for i in self.items)

    # -------------------------------------------------------------- the server's list

    def refresh_if_due(self):
        if time.time() - self.fetched_at >= REFRESH_EVERY:
            self.refresh()

    def refresh(self, wait: bool = False):
        """Fetches the list, the new files, and what the codes hold now (in the background)."""
        thread = threading.Thread(target=self._refresh, name="skins-refresh", daemon=True)
        thread.start()
        if wait:
            thread.join()

    def _refresh(self):
        with self.lock:
            if self.fetching:
                return
            self.fetching += 1
            self.problem = ""
        self._changed()
        try:
            try:
                answer = self.server.catalogue()
            except ServerError as e:
                with self.lock:
                    self.problem = "The skins could not be fetched: " + str(e)
                self.log(self.problem, "warn")
                return
            self._take_catalogue(answer)
            self._fetch_files()
            self._sync_codes()
            self._sync_purchases()
            self._sync_proofs()
            self._renew_if_due()
        finally:
            with self.lock:
                self.fetching -= 1
            self._changed()

    def _take_catalogue(self, answer: dict):
        looks = {}
        for look in answer.get("looks", []) if isinstance(answer.get("looks"), list) else []:
            if isinstance(look, dict) and _ID.match(str(look.get("id", ""))):
                looks[look["id"]] = look
        self.look_names = {k: str(v.get("name") or k)[:60] for k, v in looks.items()}

        def kofi_of(item) -> str:
            code = str(item.get("kofi", "")).lower() if isinstance(item, dict) else ""
            return code if _KOFI.match(code) else ""

        # The sets of matching skins that are out: for two or four friends, a code each
        sets = {}
        for st in answer.get("sets", []) if isinstance(answer.get("sets"), list) else []:
            of = st.get("of") if isinstance(st, dict) else None
            if isinstance(st, dict) and _ID.match(str(st.get("id", ""))) and of in (2, 4) and not isinstance(of, bool):
                sets[st["id"]] = {"id": st["id"], "name": str(st.get("name") or st["id"])[:60], "of": of,
                                  "kofi": kofi_of(st), "about": str(st.get("about", ""))[:240]}

        fresh = []
        for s in answer.get("skins", []) if isinstance(answer.get("skins"), list) else []:
            if not isinstance(s, dict) or not _ID.match(str(s.get("id", ""))):
                continue
            look_id = str(s.get("look", "") or "")
            look = looks.get(look_id, {})
            version = s.get("version", 1)
            day = str(look.get("from", "") or "")
            # A matching skin only of a set the list has (and never a look's); an earned one never sold
            of_set = sets.get(str(s.get("set", "") or "")) if not look_id else None
            earned = s.get("earned") is True
            family = s.get("family") if s.get("family") in FAMILIES else "own"
            if earned:
                family = "friends"
            elif of_set:
                family = "matching"
            elif family in ("friends", "matching"):
                family = "own"
            fresh.append({
                "id": s["id"],
                "name": str(s.get("name") or s["id"])[:60],
                "version": max(1, version if isinstance(version, int) else 1),
                "family": family,
                "look": look_id if _ID.match(look_id) else "",
                "lookName": str(look.get("name", ""))[:60],
                "lookFrom": day if _DAY.match(day) else "",
                "kofi": "" if earned or of_set else kofi_of(s),
                "lookKofi": "" if earned else kofi_of(look),
                "about": str(s.get("about", ""))[:240],
                "earned": earned,
                "set": of_set["id"] if of_set else "",
                "setName": of_set["name"] if of_set else "",
                "setOf": of_set["of"] if of_set else 0,
                "setKofi": of_set["kofi"] if of_set else "",
                "setAbout": of_set["about"] if of_set else "",
            })
        nxt = None
        n = answer.get("next")
        if isinstance(n, dict) and isinstance(n.get("skin"), dict):
            picture = tease_data_url(str(n["skin"].get("tease", "")))
            day = str(n.get("from", ""))
            if picture and _DAY.match(day):
                nxt = {"from": day, "hint": str(n.get("hint", ""))[:120], "tease": picture}
        with self.lock:
            before = {i["id"] for i in self.items}
            self.items = fresh
            self.next = nxt
            self.fetched_at = time.time()
            try:
                self._keep_list()
            except OSError:
                pass
        new = [i["name"] for i in fresh if i["id"] not in before]
        if before and new:
            self.log("New skins out: " + ", ".join(new), "success")
        self.log(f"{len(fresh)} skins are out.", "info")

    def _fetch_files(self):
        for item in list(self.items):
            sid, version = item["id"], item["version"]
            with self.lock:
                have = self.files.get(sid)
            if have and have["version"] == version:
                continue
            try:
                raw = self.server.skin_file(sid)
                skin = read_skin_file(raw, self.skin_key)
                if skin["id"] != sid:
                    raise SkinError("this file is another skin")
            except (ServerError, SkinError) as e:
                with self.lock:
                    self.problem = self.problem or f"A skin could not be fetched: {e}"
                self.log(f"Skin {sid}: {e}", "warn")
                continue
            os.makedirs(self.folder, exist_ok=True)
            for old in os.listdir(self.folder):
                if old.startswith(sid + "-v") and old.endswith(".psrptskin"):
                    try:
                        os.remove(os.path.join(self.folder, old))
                    except OSError:
                        pass
            path = os.path.join(self.folder, f"{sid}-v{version}.psrptskin")
            with open(path + ".tmp", "wb") as f:
                f.write(raw)
            os.replace(path + ".tmp", path)
            with self.lock:
                self.files[sid] = {"version": version, "skin": skin}
            self._changed()

    # -------------------------------------------------------------- codes from Ko-fi

    def _take_answer(self, code: str, answer: dict) -> dict:
        """What a redeemed (or chosen) code holds: its skins become yours, its credits are kept."""
        got = [s for s in answer.get("skins", []) if isinstance(s, str) and _ID.match(s)]
        credits = answer.get("skin_credits", 0)
        credits = credits if isinstance(credits, int) and credits > 0 else 0
        with self.settings.lock:
            owned = self.settings.get("skins_owned")
            added = [s for s in got if s not in owned]
            codes = self.settings.get("codes")
            if code not in codes:
                codes.append(code)
            all_credits = self.settings.get("skin_credits")
            if credits:
                all_credits[code] = credits
            else:
                all_credits.pop(code, None)
            changes = {"skins_owned": owned + added, "codes": codes, "skin_credits": all_credits}
            proofs = self._proofs_of(answer)
            if proofs:
                changes["proofs"] = proofs
            member = answer.get("member")
            key = answer.get("key")
            if member == "active" and isinstance(key, str) and supporter.check_key(key, self.supporter_pub)["valid"]:
                changes.update(supporter_key=key, supporter_from_code=True)
            self.settings.update(**changes)
        return {"added": added, "credits": credits, "member": member if isinstance(member, str) else "",
                "looks": [x for x in answer.get("looks", []) if isinstance(x, str)]}

    @staticmethod
    def _proofs_of(answer: dict) -> list:
        """The proofs an answer carries (well-formed text only); [] when it carries none."""
        got = answer.get("proofs")
        if not isinstance(got, list):
            return []
        return [p for p in got if isinstance(p, str) and p.startswith(ownership.PREFIX) and len(p) <= ownership.MAX_TEXT][:500]

    def _sync_proofs(self):
        """Fresh proofs for what this installation owns (the server knows its codes by its token)."""
        if not self.settings.get("codes") and not self.settings.get("proofs"):
            return
        try:
            answer = self.server.post("proof", owner=self.settings.get("owner"), inst=self.inst())
        except ServerError as e:
            code = e.body.get("code", "")
            if code == "other_installation":
                self.log("The server binds this computer's purchases to another installation key.", "warn")
            elif code not in ("no_proofs", "rate_limited") and e.status not in (400, 404):
                self.log(f"Proofs of your purchases could not be fetched: {e}", "warn")
            return
        proofs = self._proofs_of(answer)
        if proofs:
            self.settings.update(proofs=proofs)

    def _sync_codes(self):
        """What each redeemed code holds now: another computer may have chosen with it meanwhile."""
        for code in self.settings.get("codes"):
            try:
                # A purchase used through the e-mail link has no code here: asked for by its ref
                if code.startswith("ref:"):
                    self._take_answer(code, self.server.post("use", ref=code[4:], owner=self.settings.get("owner"), inst=self.inst()))
                    continue
                self._take_answer(code, self.server.post("redeem", code=code, owner=self.settings.get("owner"), inst=self.inst()))
            except ServerError as e:
                if e.status in (404, 410):
                    self.log(f"The code ending in {code[-4:]} no longer works: {e}", "warn")

    def _renew_if_due(self):
        status = self.supporter_status()
        if not self.settings.get("supporter_from_code") or not status["expires"]:
            return
        if status["expires"] - time.time() > RENEW_AHEAD:
            return
        try:
            answer = self.server.post("renew", owner=self.settings.get("owner"))
        except ServerError as e:
            self.log(f"The supporter key could not be renewed: {e}", "warn")
            return
        key = answer.get("key")
        if answer.get("member") == "active" and isinstance(key, str) and supporter.check_key(key, self.supporter_pub)["valid"]:
            self.settings.update(supporter_key=key)
            self.log("Your supporter key was renewed.", "success")

    def _act(self, what: str, work):
        with self.lock:
            if self.busy:
                return {"ok": False, "text": "Wait a moment: " + self.busy}
            self.busy = what
        self._changed()
        try:
            return work()
        except ServerError as e:
            return {"ok": False, "text": str(e)[:1].upper() + str(e)[1:] + ".", "code": e.body.get("code", ""),
                    "move": bool(e.body.get("move"))}
        finally:
            with self.lock:
                self.busy = ""
            self._changed()

    def redeem(self, text: str) -> dict:
        code = clean_code(text)
        if not code:
            return {"ok": False, "text": "This is not a code: a code has 16 letters and digits, such as ABCD-EFGH-JKLM-NPQR."}

        def work():
            answer = self.server.post("redeem", code=code, owner=self.settings.get("owner"), inst=self.inst())
            got = self._take_answer(code, answer)
            names = [self.name_of(s) for s in got["added"]]
            parts = []
            if names:
                set_name = self.set_name(str(answer.get("set") or ""))
                parts.append("Yours now: " + ", ".join(names) + (f" (the set {set_name})" if set_name else "") + ".")
            if got["credits"]:
                parts.append(f"{got['credits']} skin{'s' if got['credits'] != 1 else ''} to choose: pick them under Skins.")
            if got["member"] == "active":
                parts.append("Your supporter key is in place: every skin is yours, but Kindred, which is earned with friends.")
            elif got["member"] in ("waiting", "full", "ended"):
                parts.append({"waiting": "Your membership's key comes in a moment; this app asks again by itself.",
                              "full": "Your membership's key is in use on all its computers.",
                              "ended": "This membership has ended."}[got["member"]])
            if got["looks"] and not parts:
                parts.append("This code holds stream looks: they are for ControlTogether.")
            if not parts:
                parts.append("Redeemed. Its skins show up here on their day.")
            self.log(f"Redeemed the code ending in {code[-4:]}.", "success")
            return {"ok": True, "text": " ".join(parts)}

        return self._act("redeeming a code", work)

    def choose(self, code_end: str, skin_id: str) -> dict:
        code = next((c for c in self.settings.get("skin_credits") if c[-4:] == code_end), None)
        if not code or not _ID.match(skin_id or "") or not self.listed(skin_id):
            return {"ok": False, "text": "This skin cannot be chosen."}
        # As the server answers (403 "set", 403 "earned"): neither is ever one of the "any 4"
        if self.in_set(skin_id):
            return {"ok": False, "code": "set",
                    "text": f"{self.name_of(skin_id)} comes only with its set, a code for each friend: it can't be chosen."}
        if self.earned(skin_id):
            return {"ok": False, "code": "earned",
                    "text": f"{self.name_of(skin_id)} is earned, never sold: bring three friends to ControlTogether."}

        def work():
            which = {"ref": code[4:]} if code.startswith("ref:") else {"code": code}
            self._take_answer(code, self.server.post("choose", **which, owner=self.settings.get("owner"), skin=skin_id, inst=self.inst()))
            self.log(f"Chose {self.name_of(skin_id)} with the code ending in {code_end}.", "success")
            return {"ok": True, "text": f"{self.name_of(skin_id)} is yours for good."}

        return self._act("choosing a skin", work)

    def set_supporter_key(self, text: str) -> dict:
        text = (text or "").strip()
        status = supporter.check_key(text, self.supporter_pub)
        if text and status["state"] not in ("valid", "expired"):
            return {"ok": False, "text": status["text"]}
        self.settings.update(supporter_key=text, supporter_from_code=False)
        self._changed()
        return {"ok": True, "text": status["text"] or "The supporter key was removed."}

    def release(self) -> dict:
        def work():
            answer = self.server.post("release", owner=self.settings.get("owner"))
            # The server forgets the link of a computer given up too
            self.purchases = []
            self.settings.update(codes=[], skin_credits={}, skins_owned=[], proofs=[], kofi_linked=False, kofi_seen=[],
                                 **({"supporter_key": "", "supporter_from_code": False}
                                    if self.settings.get("supporter_from_code") else {}))
            n = answer.get("released", 0)
            self.log(f"This computer gave up its places on {n} code(s).", "info")
            return {"ok": True, "text": "This computer is removed from your purchases: another computer can take its place."}

        return self._act("removing this computer", work)

    def lost(self, email: str) -> dict:
        def work():
            self.server.post("lost", email=(email or "").strip())
            return {"ok": True, "text": "If this address bought something, a new code is on its way to it. The old one stops working."}

        return self._act("asking for your code", work)

    def move(self, text: str, email: str) -> dict:
        code = clean_code(text)
        if not code:
            return {"ok": False, "text": "This is not a code."}

        def work():
            self.server.post("move", code=code, owner=self.settings.get("owner"), email=(email or "").strip())
            return {"ok": True, "text": "If the address is the code's, a number of 6 digits is on its way to it. It is valid for an hour."}

        return self._act("moving a code", work)

    def move_confirm(self, text: str, number: str) -> dict:
        code = clean_code(text)
        if not code or not re.fullmatch(r"\d{6}", (number or "").strip()):
            return {"ok": False, "text": "Enter the code and the 6 digits from the e-mail."}

        def work():
            self._take_answer(code, self.server.post("move_confirm", code=code, owner=self.settings.get("owner"), inst=self.inst(),
                                                     number=number.strip()))
            return {"ok": True, "text": "The code is moved here, in the place of the computer used longest ago."}

        return self._act("moving a code", work)

    # -------------------------------------------------------------- your Ko-fi e-mail (ControlTogether's docs/kofi-link.md)

    def _take_purchases(self, answer: dict):
        got = []
        for p in answer.get("purchases", []) if isinstance(answer.get("purchases"), list) else []:
            if not isinstance(p, dict) or not _REF.match(str(p.get("ref", ""))):
                continue

            def ids(v):
                return [x for x in v if isinstance(x, str) and _ID.match(x)] if isinstance(v, list) else []

            def count(v):
                return v if isinstance(v, int) and v >= 0 else 0

            got.append({"ref": p["ref"], "looks": ids(p.get("looks")), "skins": ids(p.get("skins")),
                        "skin_credits": count(p.get("skin_credits")), "member": str(p.get("member") or "")[:40],
                        "used": count(p.get("used")), "most": count(p.get("most")), "here": p.get("here") is True,
                        "given": p.get("given") is True})
        with self.lock:
            self.purchases = got

    def _sync_purchases(self):
        """What the linked address bought: new purchases show up by themselves."""
        if not self.settings.get("kofi_linked"):
            return
        try:
            self._take_purchases(self.server.post("purchases", owner=self.settings.get("owner")))
        except ServerError as e:
            if e.body.get("code") == "not_linked":
                self.settings.update(kofi_linked=False)
                with self.lock:
                    self.purchases = []
        self._changed()

    def link(self, email: str) -> dict:
        address = (email or "").strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@.][^\s@]*\.[^\s@]+", address) or len(address) > 254:
            return {"ok": False, "text": "That is not an e-mail address. Type the one you pay with on Ko-fi."}

        def work():
            self.server.post("link", owner=self.settings.get("owner"), email=address)
            self.settings.update(kofi_email=address)
            self.kofi_waiting = True
            return {"ok": True, "text": "If this address bought something on Ko-fi, a number is on its way to it. Type it here within an hour."}

        result = self._act("linking your Ko-fi e-mail", work)
        if not result["ok"] and result.get("code") == "unavailable":
            result["text"] = "The skins server cannot link purchases yet."
        return result

    def link_confirm(self, number: str) -> dict:
        digits = re.sub(r"\s+", "", number or "")
        if not re.fullmatch(r"\d{6}", digits):
            return {"ok": False, "text": "The number from the e-mail has 6 digits."}

        def work():
            answer = self.server.post("link_confirm", owner=self.settings.get("owner"), number=digits)
            self._take_purchases(answer)
            self.kofi_waiting = False
            # What was there before linking is not new
            self.settings.update(kofi_linked=True, kofi_seen=[p["ref"] for p in self.purchases])
            n = len(self.purchases)
            self.log("This computer is linked to your Ko-fi e-mail.", "success")
            return {"ok": True, "text": f"Linked: {n} purchase{'s' if n != 1 else ''} found." if n
                    else "Linked. What you buy on Ko-fi with this address shows up here."}

        result = self._act("linking your Ko-fi e-mail", work)
        if not result["ok"]:
            code = result.get("code", "")
            if code in ("tries", "expired", "none"):
                self.kofi_waiting = False
                result["text"] = "This number no longer works. Ask for a new one."
        return result

    def use(self, ref: str) -> dict:
        """A linked purchase used here: taken as its code would be ("ref:<ref>" stands for the code)."""
        if not _REF.match(ref or ""):
            return {"ok": False, "text": "This purchase is not known."}

        def work():
            got = self._take_answer("ref:" + ref, self.server.post("use", ref=ref, owner=self.settings.get("owner"), inst=self.inst()))
            self._take_purchases(self.server.post("purchases", owner=self.settings.get("owner")))
            names = [self.name_of(s) for s in got["added"]]
            parts = []
            if names:
                parts.append("Yours here now: " + ", ".join(names) + ".")
            if got["credits"]:
                parts.append(f"{got['credits']} skin{'s' if got['credits'] != 1 else ''} to choose: pick them under Skins.")
            if got["member"] == "active":
                parts.append("Your supporter key is in place: every skin is yours, but Kindred, which is earned with friends.")
            if got["looks"] and not parts:
                parts.append("This purchase holds stream looks: they are for ControlTogether.")
            return {"ok": True, "text": " ".join(parts) or "It's yours here."}

        return self._act("using a purchase", work)

    def unlink(self) -> dict:
        def work():
            self.server.post("unlink", owner=self.settings.get("owner"))
            self.settings.update(kofi_linked=False, kofi_seen=[])
            with self.lock:
                self.purchases = []
            self.kofi_waiting = False
            return {"ok": True, "text": "Unlinked. What you use here stays."}

        return self._act("unlinking", work)

    def restart_link(self):
        self.kofi_waiting = False
        self._changed()

    def seen_purchases(self):
        seen = list(self.settings.get("kofi_seen"))
        for p in self.purchases:
            if p["ref"] not in seen:
                seen.append(p["ref"])
        self.settings.update(kofi_seen=seen[-500:])
        self._changed()

    def purchase_name(self, p: dict) -> str:
        if p["member"]:
            return "Membership: " + p["member"]
        skins = [self.name_of(s) for s in p["skins"]]
        if p["looks"]:
            looks = ", ".join(self.look_names.get(i, i) for i in p["looks"])
            return looks + (" with " + ", ".join(skins) if skins else "")
        if p["skin_credits"]:
            n = p["skin_credits"] + len(p["skins"])
            return "One controller skin of your choice" if n == 1 else f"Any {n} controller skins"
        return ", ".join(skins) or "A Ko-fi purchase"

    def kofi_state(self) -> dict:
        seen = set(self.settings.get("kofi_seen"))
        with self.lock:
            purchases = [dict(p) for p in self.purchases]
        out = []
        for p in purchases:
            if p["given"]:
                state = "Given away"
            elif p["here"]:
                state = "Yours here" + (f", and on {p['used'] - 1} more device{'s' if p['used'] - 1 != 1 else ''}" if p["used"] > 1 else "")
            elif p["used"]:
                state = f"In use on {p['used']} device{'s' if p['used'] != 1 else ''}"
            else:
                state = "Not used yet"
            out.append({"ref": p["ref"], "name": self.purchase_name(p), "state": state,
                        "canUse": not p["here"] and not p["given"] and p["used"] < p["most"],
                        "isNew": p["ref"] not in seen and not p["here"] and not p["given"] and p["used"] == 0})
        return {"linked": bool(self.settings.get("kofi_linked")), "email": self.settings.get("kofi_email"),
                "waiting": self.kofi_waiting, "purchases": out, "new": sum(1 for p in out if p["isNew"])}

    # -------------------------------------------------------------- for the window

    def name_of(self, skin_id: str) -> str:
        with self.lock:
            return next((i["name"] for i in self.items if i["id"] == skin_id), skin_id)

    def set_name(self, set_id: str) -> str:
        """A set's name, as the list has it ('' for one it doesn't)."""
        with self.lock:
            return next((i.get("setName") or set_id for i in self.items if set_id and i.get("set") == set_id), "")

    def next_skin(self) -> dict | None:
        """The next look's skin's tease, while its day is still ahead; with the days left."""
        with self.lock:
            nxt = dict(self.next) if self.next else None
        if not nxt:
            return None
        try:
            day = datetime.date.fromisoformat(nxt["from"])
        except ValueError:
            return None
        left = (day - _today()).days
        if left <= 0:
            return None
        nxt.update(days=left, weekday=day.strftime("%A"), date=f"{day.day} {day.strftime('%b')}",
                   when="tomorrow" if left == 1 else f"in {left} days")
        return nxt

    def state(self) -> dict:
        status = self.supporter_status()
        proven = self.proven()
        listed = set(self.settings.get("skins_owned")) if not self.proofs_needed() else set()
        today = _today()
        with self.lock:
            items = []
            for i in self.items:
                new = False
                if i.get("lookFrom"):
                    try:
                        new = 0 <= (today - datetime.date.fromisoformat(i["lookFrom"])).days < 7
                    except ValueError:
                        new = False
                bought = i["id"] in proven or i["id"] in listed
                entry = self.files.get(i["id"])
                earned = i.get("earned") is True or bool(entry and entry["skin"].get("earned") is True)
                set_id = i.get("set") or ""
                # A matching skin's item is its set's (a code for each friend), never its own; an earned one has none
                kofi = i.get("setKofi", "") if set_id else ("" if earned else i["kofi"])
                # Earned by the list or by its signed file: "Earned with friends", whatever family the list says
                family = "friends" if earned else ("own" if i.get("family") == "friends" else i.get("family", "own"))
                items.append({**i, "earned": earned, "set": set_id, "family": family,
                              "owned": (status["valid"] and not earned) or bought,
                              "bought": bought, "here": i["id"] in self.files, "new": new,
                              "kofiUrl": "" if earned else (keys.kofi_item(kofi) if kofi else keys.KOFI_SHOP),
                              "lookKofiUrl": keys.kofi_item(i["lookKofi"]) if i["lookKofi"] and not earned and not set_id else ""})
            return {
                "skins": items,
                "next": self.next_skin(),
                "problem": self.problem,
                "fetching": self.fetching > 0,
                "busy": self.busy,
                "supporter": {k: status[k] for k in ("state", "valid", "until", "text")},
                "supporterFromCode": bool(self.settings.get("supporter_from_code")),
                "credits": [{"code": c[-4:], "left": n} for c, n in self.settings.get("skin_credits").items() if n > 0],
                "codes": [c[-4:] for c in self.settings.get("codes") if not c.startswith("ref:")],
                "kofi": self.kofi_state(),
            }
