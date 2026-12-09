import os
from urllib.parse import quote

import pytest

from cryptopad import paths
from cryptopad.server import Core, create_app
from cryptopad.settings import DRAWN_FROM, SHAPE_COLOURS, Settings
from cryptopad.skins import Skins

from .helpers import KeyPair, skin


class NoServer:
    def catalogue(self):
        raise AssertionError("no network in these tests")


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv("CRYPTOPAD_DATA", str(tmp_path))
    keys = KeyPair()
    settings = Settings()
    skins = Skins(settings, folder=str(tmp_path / "skins"), skin_key=keys.public, supporter_key=keys.public,
                  server=NoServer())
    skins.files["test-skin"] = {"version": 1, "skin": skin()}
    skins.items = [{"id": "test-skin", "name": "Test Skin", "version": 1, "family": "own", "look": "",
                    "lookName": "", "lookFrom": "", "kofi": "", "lookKofi": "", "about": ""}]
    c = Core(settings, skins, 5001, "192.168.1.20")
    c.keys = keys
    return c


@pytest.fixture
def client(core):
    return create_app(core).test_client()


LOCAL = {"REMOTE_ADDR": "127.0.0.1"}
LAN = {"REMOTE_ADDR": "192.168.1.50"}


def test_overlay_is_for_the_network_too(client):
    assert client.get("/", environ_base=LAN).status_code == 200
    assert client.get("/api/overlay", environ_base=LAN).status_code == 200
    assert client.get("/api/status", environ_base=LAN).json["app"] == "CryptoPad"


def test_panel_only_on_this_computer(client, core):
    assert client.get("/app", environ_base=LAN).status_code == 403
    assert client.get("/api/state", environ_base=LAN).status_code == 403
    page = client.get("/app", environ_base=LOCAL)
    assert page.status_code == 200 and core.token in page.get_data(as_text=True)
    # Another name for this computer (a rebinding page) is refused
    assert client.get("/api/state", environ_base=LOCAL, headers={"Host": "evil.example:5001"}).status_code == 403


def test_changes_need_the_token(client, core):
    assert client.post("/api/settings", json={"shape": "xb"}, environ_base=LOCAL).status_code == 403
    ok = client.post("/api/settings", json={"shape": "xb"}, environ_base=LOCAL, headers={"X-CryptoPad": core.token})
    assert ok.status_code == 200 and core.settings.get("shape") == "xb"
    lan = client.post("/api/settings", json={"shape": "ds"}, environ_base=LAN, headers={"X-CryptoPad": core.token})
    assert lan.status_code == 403


def test_a_skin_not_yours_is_not_worn(client, core):
    r = client.post("/api/settings", json={"look": "skin:test-skin"}, environ_base=LOCAL, headers={"X-CryptoPad": core.token})
    assert r.status_code == 403
    drawn = client.get("/api/drawing?shape=xb&look=skin:test-skin", environ_base=LOCAL).json
    assert drawn["kind"] == "colour" and drawn["folder"] == "Xbox (white)"
    # The panel may try it on, with its token
    tried = client.get("/api/drawing?shape=xb&look=skin:test-skin&try=" + core.token, environ_base=LOCAL).json
    assert tried["kind"] == "skin" and tried["owned"] is False


def test_a_skin_of_yours(client, core):
    core.settings.update(skins_owned=["test-skin"])
    r = client.post("/api/settings", json={"look": "skin:test-skin"}, environ_base=LOCAL, headers={"X-CryptoPad": core.token})
    assert r.status_code == 200
    drawn = client.get("/api/drawing?shape=ds4", environ_base=LAN).json
    assert drawn["kind"] == "skin" and drawn["names"][0] == "back"
    svg = client.get("/sprite/test-skin/1/ds4/front.svg", environ_base=LAN)
    assert svg.status_code == 200 and svg.mimetype == "image/svg+xml"
    assert svg.headers["Content-Security-Policy"] == "default-src 'none'"
    assert client.get("/sprite/test-skin/2/ds4/front.svg").status_code == 404
    assert client.get("/sprite/test-skin/1/ds4/rest.svg").status_code == 200


def test_free_colours_and_pictures(client, core):
    drawn = client.get("/api/drawing?shape=xb&look=colour:PS5%20(nova%20pink)").json
    assert drawn["kind"] == "colour" and drawn["folder"] == "Xbox (deep pink)" and drawn["name"] == "Deep Pink"
    assert drawn["follows"] is True
    drawn = client.get("/api/drawing?shape=xb&look=colour:Xbox%20(blue)").json
    assert drawn["folder"] == "Xbox (blue)" and drawn["name"] == "Blue"
    drawn = client.get("/api/drawing?shape=xb&look=colour:Xbox%20(elite%20series%202)").json
    assert drawn["folder"] == "Xbox (elite series 2)" and drawn["name"] == "Elite Series 2" and drawn["follows"] is False
    assert client.get("/pad/PS5%20(nova%20pink)/base.png").status_code == 200
    assert client.get("/pad/../server.py").status_code == 404


def test_an_overlay_with_a_colour_this_version_does_not_know(client, core):
    # Your own colours, as if the address named none (the PS4 then the nearest to your PS5 colour)
    core.settings.update(colours={"ds": "PS5 (galactic purple)", "ds4": "", "xb": "Xbox (blue)"})
    drawn = client.get("/api/drawing?shape=ds4&look=colour:PS4%20(jet%20black)").json
    assert (drawn["folder"], drawn["follows"]) == ("PS4 (electric purple)", True)
    drawn = client.get("/api/drawing?shape=xb&look=colour:Xbox%20(some%20new%20red)").json
    assert (drawn["folder"], drawn["follows"]) == ("Xbox (blue)", False)


def test_every_picture_of_every_colour(client):
    # A drawn colour's own pictures, and the others from the colour it is drawn from
    pads = os.path.join(paths.web_dir(), "pad")
    for shape in ("ds4", "xb"):
        for folder in SHAPE_COLOURS[shape]:
            source = DRAWN_FROM.get(folder, folder)
            for name in os.listdir(os.path.join(pads, source)):
                if not name.endswith(".svg"):
                    continue
                got = client.get("/pad/" + quote(f"{folder}/{name}"))
                assert got.status_code == 200, f"{folder}/{name}"
                own = os.path.join(pads, folder, name)
                with open(own if os.path.isfile(own) else os.path.join(pads, source, name), "rb") as f:
                    assert got.data == f.read()
    assert client.get("/pad/" + quote("PS4 (gold)/base.svg")).data != client.get("/pad/" + quote("PS4 (blue)/base.svg")).data
    assert client.get("/pad/" + quote("PS4 (gold)/nothing.svg")).status_code == 404
    assert client.get("/pad/" + quote("PS4 (gold)/../../server.py")).status_code == 404
    assert client.get("/pad/" + quote("PS4 (gold)")).status_code == 404


def test_picking_a_colour_per_controller(client, core):
    pick = lambda shape, folder: client.post("/api/settings", json={"colour": {"shape": shape, "folder": folder}},  # noqa: E731
                                             environ_base=LOCAL, headers={"X-CryptoPad": core.token})
    assert pick("xb", "Xbox (blue)").status_code == 200
    assert core.settings.get("colours")["xb"] == "Xbox (blue)"
    assert client.get("/api/drawing?shape=xb").json["folder"] == "Xbox (blue)"
    assert client.get("/api/drawing?shape=ds4").json["folder"] == "PS4 (white)"  # still the nearest of White
    pick("xb", "PS5 (nova pink)")  # not an Xbox colour: refused
    assert core.settings.get("colours")["xb"] == "Xbox (blue)"
    pick("xb", "")
    assert client.get("/api/drawing?shape=xb").json["follows"] is True
    state = client.get("/api/state", environ_base=LOCAL).json
    names = [c["name"] for c in state["palette"]["xb"]]
    assert len(names) == 17 and names[:4] == ["Black", "White", "Blue", "Dracula"] and "Elite Series 2" in names
    assert len(state["palette"]["ds4"]) == 15 and len(state["palette"]["ds"]) == 14


def test_events_say_hello_with_the_version(client, core):
    from cryptopad import VERSION
    response = client.get("/events", environ_base=LAN, buffered=False)
    stream = iter(response.response)
    first = next(stream).decode() + next(stream).decode()
    assert "event: hello" in first and VERSION in first
    response.close()


def test_the_new_skin_of_the_week_is_shown_once(client, core):
    """The panel says which week's skin it showed (seenSkin): kept once each, the last hundred, and in the state."""
    post = lambda body: client.post("/api/settings", json=body, environ_base=LOCAL, headers={"X-CryptoPad": core.token})
    assert client.get("/api/state", environ_base=LOCAL).json["seenSkins"] == []
    assert post({"seenSkin": "neon-night"}).json["ok"]
    assert post({"seenSkin": "neon-night"}).json["ok"]
    assert client.get("/api/state", environ_base=LOCAL).json["seenSkins"] == ["neon-night"]
    for i in range(120):
        post({"seenSkin": f"skin-{i}"})
    seen = client.get("/api/state", environ_base=LOCAL).json["seenSkins"]
    assert len(seen) == 100 and seen[-1] == "skin-119" and "neon-night" not in seen
    # Nothing else but a short id is kept
    post({"seenSkin": "x" * 65})
    post({"seenSkin": 7})
    assert client.get("/api/state", environ_base=LOCAL).json["seenSkins"] == seen


def test_your_kofi_email_routes_are_this_computers_and_need_the_token(client, core):
    # Not over the network, not without the token
    assert client.post("/api/kofi/link", json={"email": "a@example.com"}, environ_base=LAN, headers={"X-CryptoPad": core.token}).status_code == 403
    assert client.post("/api/kofi/link", json={"email": "a@example.com"}, environ_base=LOCAL).status_code == 403
    token = {"X-CryptoPad": core.token}
    bad = client.post("/api/kofi/link", json={"email": "no address"}, environ_base=LOCAL, headers=token).json
    assert bad["ok"] is False and "e-mail address" in bad["text"]
    short = client.post("/api/kofi/confirm", json={"number": "12"}, environ_base=LOCAL, headers=token).json
    assert short["ok"] is False and "6 digits" in short["text"]
    unknown = client.post("/api/kofi/use", json={"ref": "nope"}, environ_base=LOCAL, headers=token).json
    assert unknown["ok"] is False
    state = client.get("/api/state", environ_base=LOCAL).json
    assert state["kofi"] == {"linked": False, "email": "", "waiting": False, "purchases": [], "new": 0}


def test_a_purchase_is_named_in_words_one_skin_or_several(core):
    # A code with one skin to choose is not "Any 1 controller skins"
    one = {"member": "", "looks": [], "skins": [], "skin_credits": 1}
    four = {"member": "", "looks": [], "skins": ["test-skin"], "skin_credits": 3}
    assert core.skins.purchase_name(one) == "One controller skin of your choice"
    assert core.skins.purchase_name(four) == "Any 4 controller skins"
