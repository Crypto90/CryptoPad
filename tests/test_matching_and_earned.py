"""Matching skins (sets for two or four friends) and an earned skin (Kindred), as ControlTogether has them:
a set's skin is had only with its set (its item: a code for each friend), never with "any 4" credits; an
earned skin is never sold and never a supporter's by the key, only by a code or proof that covers it."""

import pytest

from cryptopad import keys
from cryptopad.settings import Settings
from cryptopad.skins import FAMILIES, Skins

from .helpers import KeyPair, skin


class NoServer:
    def catalogue(self):
        raise AssertionError("no network here")

    def post(self, *args, **kwargs):
        raise AssertionError("refused before asking the server")


LIST = {
    "looks": [{"id": "out-look", "name": "Out Look", "from": "2020-01-03", "kofi": "aaaa1111"}],
    "skins": [
        {"id": "look-skin", "name": "Look Skin", "version": 1, "family": "look", "look": "out-look", "kofi": "bbbb2222"},
        {"id": "golden-hour", "name": "Golden Hour", "version": 1, "family": "matching", "set": "pair-fit", "kofi": "eeee5555"},
        {"id": "blue-hour", "name": "Blue Hour", "version": 1, "family": "matching", "set": "pair-fit"},
        {"id": "ace-spades", "name": "Ace of Spades", "version": 1, "family": "matching", "set": "four-kind"},
        {"id": "ace-hearts", "name": "Ace of Hearts", "version": 1, "family": "matching", "set": "four-kind"},
        {"id": "ace-clubs", "name": "Ace of Clubs", "version": 1, "family": "matching", "set": "four-kind"},
        {"id": "ace-diamonds", "name": "Ace of Diamonds", "version": 1, "family": "matching", "set": "four-kind"},
        # A set the list doesn't have, and a "matching" skin of none: drawn as our own, sold as any skin
        {"id": "stray", "name": "Stray", "version": 1, "family": "matching", "set": "no-such-set", "kofi": "ffff6666"},
        {"id": "kindred", "name": "Kindred", "version": 1, "family": "friends", "earned": True, "kofi": "9999zzzz"},
        {"id": "walnut", "name": "Walnut", "version": 1, "family": "classic", "kofi": "cccc3333"},
    ],
    "sets": [
        {"id": "pair-fit", "name": "Pair Fit", "of": 2, "kofi": "dddd4444", "about": "Two skies cut as one jigsaw."},
        {"id": "four-kind", "name": "Four Kind", "of": 4, "kofi": "gggg7777"},
        {"id": "broken", "name": "Broken", "of": 3},
    ],
}


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    keypair = KeyPair()

    def build():
        s = Skins(Settings(), folder=str(tmp_path / "skins"), skin_key=keypair.public, supporter_key=keypair.public,
                  server=NoServer(), proof_key="")
        s._take_catalogue(LIST)
        return s
    build.keys = keypair
    return build


def item(s, sid):
    return next(i for i in s.state()["skins"] if i["id"] == sid)


def test_the_families_in_controltogethers_order():
    assert FAMILIES == ("look", "friends", "matching", "classic", "own")


def test_a_set_and_its_skins(make):
    s = make()
    golden = item(s, "golden-hour")
    assert (golden["family"], golden["set"], golden["setName"], golden["setOf"]) == ("matching", "pair-fit", "Pair Fit", 2)
    assert golden["setAbout"] == "Two skies cut as one jigsaw."
    # Its item is the set's (a code for each friend), never one of its own
    assert golden["kofiUrl"] == keys.kofi_item("dddd4444") and golden["kofi"] == ""
    assert golden["lookKofiUrl"] == ""
    assert item(s, "ace-hearts")["setOf"] == 4 and item(s, "ace-hearts")["kofiUrl"] == keys.kofi_item("gggg7777")
    stray = item(s, "stray")
    assert (stray["family"], stray["set"], stray["kofiUrl"]) == ("own", "", keys.kofi_item("ffff6666"))


def test_kindred_is_earned_and_never_sold(make):
    s = make()
    k = item(s, "kindred")
    assert (k["family"], k["earned"], k["kofiUrl"], k["lookKofiUrl"], k["owned"]) == ("friends", True, "", "", False)
    assert s.earned("kindred") and not s.earned("walnut")


def test_a_supporter_has_every_skin_but_the_earned_one(make):
    s = make()
    s.settings.update(supporter_key=make.keys.supporter_key())
    assert s.owned("golden-hour") and s.owned("ace-spades") and s.owned("walnut")
    assert not s.owned("kindred")
    assert item(s, "kindred")["owned"] is False and item(s, "golden-hour")["owned"] is True


def test_the_signed_file_alone_makes_it_earned(make):
    """A server that doesn't list "earned" (one from before Kindred): the skin's signed file says it."""
    s = make()
    for i in s.items:
        i["earned"] = False
    s.files["kindred"] = {"version": 1, "skin": {**skin("kindred", "Kindred"), "earned": True}}
    s.settings.update(supporter_key=make.keys.supporter_key())
    assert s.earned("kindred") and not s.owned("kindred")
    assert item(s, "kindred")["earned"] is True and item(s, "kindred")["owned"] is False


def test_earned_is_yours_by_its_code(make):
    s = make()
    s.settings.update(supporter_key=make.keys.supporter_key(), skins_owned=["kindred"])
    assert s.owned("kindred")
    assert item(s, "kindred")["owned"] and item(s, "kindred")["bought"]


def test_any_four_never_picks_a_set_or_earned_skin(make):
    s = make()
    s.settings.update(skin_credits={"ABCDEFGHJKMNPQRS": 4})
    got = s.choose("PQRS", "golden-hour")
    assert not got["ok"] and got["code"] == "set" and "comes only with its set" in got["text"]
    got = s.choose("PQRS", "kindred")
    assert not got["ok"] and got["code"] == "earned" and "earned, never sold" in got["text"]


def test_the_kept_list_remembers_sets_and_earned(make):
    s = make()
    s._keep_list()
    # Another start: the list as kept on this computer, no server asked
    kept = Skins(Settings(), folder=s.folder, skin_key=make.keys.public, supporter_key=make.keys.public,
                 server=NoServer(), proof_key="")
    golden = next(i for i in kept.items if i["id"] == "golden-hour")
    assert golden["set"] == "pair-fit" and golden["setKofi"] == "dddd4444"
    assert kept.earned("kindred")
    kept.settings.update(supporter_key=make.keys.supporter_key())
    assert not kept.owned("kindred")


def test_a_list_from_before_sets_still_reads(make):
    """A kept list of 0.3.7 (no set, no earned): every skin as it was."""
    s = make()
    s.items = [{k: v for k, v in i.items() if k not in ("set", "setName", "setOf", "setKofi", "setAbout", "earned")}
               for i in s.items]
    walnut = item(s, "walnut")
    assert walnut["set"] == "" and walnut["earned"] is False and walnut["kofiUrl"] == keys.kofi_item("cccc3333")


def test_the_server_answers_sets_and_earned_with_its_own_words(make, monkeypatch):
    """The server's refusals (403 "set", 403 "earned") reach the panel with their code."""
    from cryptopad.looksserver import ServerError
    s = make()
    s.items = [i for i in s.items if i["id"] != "golden-hour"] + [{**item(s, "golden-hour"), "set": ""}]
    s.settings.update(skin_credits={"ABCDEFGHJKMNPQRS": 4})

    class Refusing(NoServer):
        def post(self, action, **kw):
            raise ServerError("this skin comes only with its set", 403, {"ok": False, "code": "set"})
    s.server = Refusing()
    got = s.choose("PQRS", "golden-hour")
    assert not got["ok"] and got["code"] == "set" and got["text"].startswith("This skin comes only with its set")
