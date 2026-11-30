import hashlib
import http.server
import json
import os
import threading

import pytest

from cryptopad import updater
from cryptopad.updater import Updater, asset_name, newer, old_copy, parse_sums, parse_version, swap_file


class FakeSettings:
    def __init__(self):
        self.data = {"check_updates": True}

    def get(self, key):
        return self.data.get(key)

    def update(self, **kw):
        self.data.update(kw)


def test_versions():
    assert parse_version("v0.3.0") == (0, 3, 0)
    assert parse_version("1.2") == (1, 2, 0)
    assert parse_version("0.3.0-beta") is None
    assert newer("v0.3.1", "0.3.0") and newer("1.0.0", "0.9.9")
    assert not newer("0.3.0", "0.3.0") and not newer("v0.2.3", "0.3.0") and not newer("nonsense", "0.3.0")


def test_assets_by_system():
    assert asset_name("win32") == "CryptoPad.exe"
    assert asset_name("darwin") == "CryptoPad-macOS.zip"
    assert asset_name("linux") == "CryptoPad-Linux"


def test_sums():
    text = "a" * 64 + "  CryptoPad.exe\n" + "B" * 64 + " *CryptoPad-macOS.zip\nnot a line\n"
    assert parse_sums(text) == {"CryptoPad.exe": "a" * 64, "CryptoPad-macOS.zip": "b" * 64}


def test_old_copies():
    assert old_copy("/x/CryptoPad.exe") == "/x/CryptoPad.old.exe"
    assert old_copy("/Applications/CryptoPad.app") == "/Applications/CryptoPad.old.app"
    assert old_copy("/opt/CryptoPad-Linux") == "/opt/CryptoPad-Linux.old"


def test_swap_file(tmp_path):
    target = tmp_path / "CryptoPad.exe"
    target.write_bytes(b"old")
    new = tmp_path / "new.bin"
    new.write_bytes(b"new")
    swap_file(str(target), str(new))
    assert target.read_bytes() == b"new"
    assert (tmp_path / "CryptoPad.old.exe").read_bytes() == b"old"


def test_source_runs_get_no_one_click():
    assert "source" in updater.why_not_here(None)
    assert "Applications" in updater.why_not_here("/private/var/folders/x/AppTranslocation/y/CryptoPad.app")


@pytest.fixture
def release(tmp_path):
    """A fake GitHub release of 9.9.9, served locally."""
    files = tmp_path / "srv"
    files.mkdir()
    name = asset_name()
    payload = b"the new CryptoPad" * 1000
    (files / name).write_bytes(payload)
    (files / "SHA256SUMS.txt").write_text(hashlib.sha256(payload).hexdigest() + "  " + name + "\n")

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(files), **kw)

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    (files / "latest.json").write_text(json.dumps({
        "tag_name": "v9.9.9", "body": "Better things.", "html_url": base, "draft": False, "prerelease": False,
        "assets": [{"name": name, "size": len(payload), "browser_download_url": base + name},
                   {"name": "SHA256SUMS.txt", "size": 80, "browser_download_url": base + "SHA256SUMS.txt"}]}))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield {"feed": base + "latest.json", "files": files, "payload": payload, "name": name}
    httpd.shutdown()


def test_check_finds_the_new_version(release):
    u = Updater(FakeSettings(), feed=release["feed"])
    u.ctx = None
    u.check(wait=True)
    s = u.state()
    assert s["release"]["version"] == "9.9.9" and s["release"]["notes"] == "Better things."
    assert s["release"]["asset"] == release["name"]


def test_install_swaps_and_restarts(release, tmp_path, monkeypatch):
    if updater.sys.platform == "darwin":
        pytest.skip("the macOS path unpacks a zipped .app; tested with a real build")
    program = tmp_path / "app"
    program.mkdir()
    target = program / "CryptoPad"
    target.write_bytes(b"old program")
    monkeypatch.setattr(updater, "install_target", lambda: str(target))
    started = []
    monkeypatch.setattr(updater, "restart", lambda t: started.append(t))
    u = Updater(FakeSettings(), feed=release["feed"])
    u.ctx = None
    u.check(wait=True)
    quit_called = threading.Event()
    assert u.install(quit_called.set)["ok"]
    assert quit_called.wait(10)
    assert target.read_bytes() == release["payload"]
    assert started == [str(target)]


def test_a_damaged_download_changes_nothing(release, tmp_path, monkeypatch):
    (release["files"] / release["name"]).write_bytes(b"x" * len(release["payload"]))
    program = tmp_path / "app"
    program.mkdir()
    target = program / ("CryptoPad.app" if updater.sys.platform == "darwin" else "CryptoPad")
    if updater.sys.platform == "darwin":
        target.mkdir()
    else:
        target.write_bytes(b"old program")
    monkeypatch.setattr(updater, "install_target", lambda: str(target))
    monkeypatch.setattr(updater, "restart", lambda t: pytest.fail("must not restart"))
    u = Updater(FakeSettings(), feed=release["feed"])
    u.ctx = None
    u.check(wait=True)
    assert u.install(lambda: pytest.fail("must not quit"))["ok"]
    for _ in range(100):
        if u.state()["phase"] == "failed":
            break
        threading.Event().wait(0.05)
    assert u.state()["phase"] == "failed"
    assert "checksum" in u.state()["problem"]
    assert os.path.exists(target) and sorted(os.listdir(program)) == [target.name]
