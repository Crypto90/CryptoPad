import pytest

from cryptopad.server import Core, create_app
from cryptopad.settings import Settings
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
    assert drawn["kind"] == "colour" and drawn["colour"] == "PS5"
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


def test_free_colours_and_pictures(client):
    drawn = client.get("/api/drawing?shape=xb&look=colour:PS5%20(nova%20pink)").json
    assert drawn == {"kind": "colour", "shape": "xb", "colour": "PS5 (nova pink)", "owned": True}
    assert client.get("/pad/PS5%20(nova%20pink)/base.png").status_code == 200
    assert client.get("/pad/../server.py").status_code == 404
