"""Updates: CryptoPad asks GitHub for its newest release, and installs it with one click.

The check reads the project's latest release (``api.github.com``; nothing about you is sent). The
built app then downloads its own file of that release, checks it against the release's
``SHA256SUMS.txt``, puts it in place of itself and starts again:

- Windows and Linux: the program file is renamed aside (a running program may be renamed), the new
  one takes its name, the old one is deleted on the next start.
- macOS: the new ``CryptoPad.app`` is unpacked next to the old one (with ``ditto``, which keeps its
  links), the old one is set aside, and the new one opened.

Run from the source code, CryptoPad only says that there is a new version.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

from . import VERSION

FEED = "https://api.github.com/repos/Crypto90/CryptoPad/releases/latest"
CHECK_EVERY = 6 * 3600
TIMEOUT = 30
MAX_DOWNLOAD = 400 * 1024 * 1024

#: The release file each system's build is, as the build workflow names them.
ASSETS = {"win32": "CryptoPad.exe", "darwin": "CryptoPad-macOS.zip", "linux": "CryptoPad-Linux"}
SUMS = "SHA256SUMS.txt"


def parse_version(text: str):
    """(0, 3, 0) from "v0.3.0" or "0.3.0"; None for anything else."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", (text or "").strip())
    return tuple(int(x or 0) for x in m.groups()) if m else None


def newer(candidate: str, current: str = VERSION) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    return bool(a and b and a > b)


def asset_name(platform: str = sys.platform) -> str:
    return ASSETS.get("linux" if platform.startswith("linux") else platform, "")


def parse_sums(text: str) -> dict:
    """``sha256  name`` lines (as sha256sum writes them) as {name: sha256}."""
    out = {}
    for line in (text or "").splitlines():
        m = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(\S.*)", line.strip())
        if m:
            out[m.group(2).strip()] = m.group(1).lower()
    return out


def _context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:  # pragma: no cover
        return ssl.create_default_context()


def install_target():
    """What an update replaces: the program file, or on macOS the .app; None when run from source."""
    if not getattr(sys, "frozen", False):
        return None
    exe = os.path.abspath(sys.executable)
    if sys.platform == "darwin":
        app = os.path.dirname(os.path.dirname(os.path.dirname(exe)))
        return app if app.endswith(".app") else None
    return exe


def why_not_here(target) -> str:
    """'' if an update can be put in place here; why not otherwise."""
    if target is None:
        return "Run from the source code: update it with git pull, or download the app."
    if "/AppTranslocation/" in target:
        return "Move CryptoPad to your Applications folder first, then update here."
    if not os.access(os.path.dirname(target), os.W_OK):
        return "CryptoPad's folder is not writable: download the new version by hand."
    return ""


def old_copy(target: str) -> str:
    """Where the replaced version waits until the next start."""
    if target.endswith(".app"):
        return target[:-4] + ".old.app"
    root, ext = os.path.splitext(target)
    return root + ".old" + ext


def swap_file(target: str, new_file: str) -> None:
    """Puts a new program file in place of the running one (Windows, Linux)."""
    old = old_copy(target)
    if os.path.exists(old):
        os.remove(old)
    os.replace(target, old)
    try:
        os.replace(new_file, target)
    except OSError:
        os.replace(old, target)
        raise
    if not sys.platform.startswith("win"):
        os.chmod(target, 0o755)


def swap_app(target: str, new_app: str) -> None:
    """Puts a new CryptoPad.app in place of the running one (macOS)."""
    old = old_copy(target)
    if os.path.exists(old):
        shutil.rmtree(old, ignore_errors=True)
    os.replace(target, old)
    try:
        os.replace(new_app, target)
    except OSError:
        os.replace(old, target)
        raise


def clean_old() -> None:
    """Deletes the version an update replaced, once it no longer runs (in the background)."""
    target = install_target()
    if not target:
        return
    old = old_copy(target)

    def work():
        for _ in range(60):
            if not os.path.exists(old):
                return
            try:
                if os.path.isdir(old):
                    shutil.rmtree(old)
                else:
                    os.remove(old)
                return
            except OSError:
                time.sleep(1)

    threading.Thread(target=work, name="update-cleanup", daemon=True).start()


def restart(target: str) -> None:
    """Starts the new version with this one's options; it waits until this one has quit."""
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    args = [a for a in sys.argv[1:] if a != "--after-update"] + ["--after-update"]
    if sys.platform == "darwin":
        program = os.path.join(target, "Contents", "MacOS", "CryptoPad")
        subprocess.Popen([program, *args], env=env, start_new_session=True, close_fds=True)
    elif sys.platform.startswith("win"):
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([target, *args], env=env, creationflags=flags, close_fds=True)
    else:
        subprocess.Popen([target, *args], env=env, start_new_session=True, close_fds=True)


class Updater:
    def __init__(self, settings, log=None, feed: str | None = None):
        self.settings = settings
        self.feed = feed or os.environ.get("CRYPTOPAD_UPDATE_FEED") or FEED
        self.log = log or (lambda text, level="info": None)
        self.lock = threading.Lock()
        self.listeners = []
        self.release = None   # {"version", "notes", "url", "asset", "size", "download", "sums"}
        self.checked_at = 0.0
        self.checking = False
        self.problem = ""
        self.progress = None  # 0..1 while downloading
        self.phase = ""       # "", "downloading", "installing", "restarting", "failed"
        self.ctx = _context()

    def on_change(self, callback):
        self.listeners.append(callback)

    def _changed(self):
        for callback in list(self.listeners):
            try:
                callback()
            except Exception:  # noqa: BLE001
                pass

    def _get(self, url: str, limit: int, accept: str = "application/octet-stream") -> bytes:
        request = urllib.request.Request(url, headers={"User-Agent": "CryptoPad/" + VERSION, "Accept": accept})
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=self.ctx) as r:
            return r.read(limit + 1)

    # -------------------------------------------------------------- checking

    def check(self, wait: bool = False):
        thread = threading.Thread(target=self._check, name="update-check", daemon=True)
        thread.start()
        if wait:
            thread.join()

    def check_if_due(self):
        if self.settings.get("check_updates") is not False and time.time() - self.checked_at >= CHECK_EVERY:
            self.check()

    def _check(self):
        with self.lock:
            if self.checking:
                return
            self.checking = True
            self.problem = ""
        self._changed()
        try:
            raw = self._get(self.feed, 1024 * 1024, "application/vnd.github+json")
            data = json.loads(raw.decode("utf-8"))
            tag = str(data.get("tag_name", ""))
            assets = {a.get("name"): a for a in data.get("assets", []) if isinstance(a, dict)}
            mine = assets.get(asset_name())
            sums = assets.get(SUMS)
            release = None
            if newer(tag) and not data.get("draft") and not data.get("prerelease"):
                release = {
                    "version": tag.lstrip("v"),
                    "notes": str(data.get("body") or "")[:6000],
                    "url": str(data.get("html_url") or "https://github.com/Crypto90/CryptoPad/releases"),
                    "asset": mine.get("name") if mine else "",
                    "size": int(mine.get("size", 0)) if mine else 0,
                    "download": mine.get("browser_download_url", "") if mine else "",
                    "sums": sums.get("browser_download_url", "") if sums else "",
                }
            with self.lock:
                self.release = release
                self.checked_at = time.time()
            if release:
                self.log(f"CryptoPad {release['version']} is out.", "success")
        except (urllib.error.URLError, OSError, ValueError, TypeError) as e:
            with self.lock:
                self.problem = f"Could not check for updates ({getattr(e, 'reason', e)})."
                self.checked_at = time.time()
        finally:
            with self.lock:
                self.checking = False
            self._changed()

    # -------------------------------------------------------------- installing

    def install(self, on_restart) -> dict:
        """Downloads, checks and puts the new version in place, then restarts (in the background)."""
        with self.lock:
            release = self.release
            busy = self.phase in ("downloading", "installing", "restarting")
        target = install_target()
        why = why_not_here(target)
        if busy:
            return {"ok": False, "text": "The update is already on its way."}
        if not release:
            return {"ok": False, "text": "There is no new version."}
        if why:
            return {"ok": False, "text": why}
        if not release["download"] or not release["sums"]:
            return {"ok": False, "text": "This release has no file for this system: download it by hand."}
        threading.Thread(target=self._install, args=(release, target, on_restart), name="update", daemon=True).start()
        return {"ok": True, "text": "Downloading the update…"}

    def _set(self, phase: str, progress=None, problem: str = ""):
        with self.lock:
            self.phase, self.progress, self.problem = phase, progress, problem
        self._changed()

    def _download(self, url: str, path: str, size: int) -> str:
        digest = hashlib.sha256()
        got = 0
        request = urllib.request.Request(url, headers={"User-Agent": "CryptoPad/" + VERSION})
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=self.ctx) as r, open(path, "wb") as f:
            last = 0.0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                got += len(chunk)
                if got > MAX_DOWNLOAD:
                    raise ValueError("the download is larger than any CryptoPad")
                digest.update(chunk)
                f.write(chunk)
                if size and time.monotonic() - last > 0.2:
                    last = time.monotonic()
                    self._set("downloading", min(1.0, got / size))
        if size and got != size:
            raise ValueError("the download is incomplete")
        return digest.hexdigest()

    def _install(self, release: dict, target: str, on_restart):
        folder = os.path.dirname(target)
        work = tempfile.mkdtemp(prefix=".cryptopad-update-", dir=folder)
        try:
            self._set("downloading", 0.0)
            sums = parse_sums(self._get(release["sums"], 64 * 1024).decode("utf-8", "replace"))
            want = sums.get(release["asset"])
            if not want:
                raise ValueError("the release lists no checksum for this file")
            path = os.path.join(work, release["asset"])
            if self._download(release["download"], path, release["size"]) != want:
                raise ValueError("the download does not match its checksum")
            self._set("installing", 1.0)
            if sys.platform == "darwin":
                unpacked = os.path.join(work, "unpacked")
                subprocess.run(["/usr/bin/ditto", "-x", "-k", path, unpacked], check=True, capture_output=True)
                apps = [n for n in os.listdir(unpacked) if n.endswith(".app")]
                if len(apps) != 1:
                    raise ValueError("the download holds no CryptoPad.app")
                subprocess.run(["/usr/bin/xattr", "-dr", "com.apple.quarantine", os.path.join(unpacked, apps[0])],
                               capture_output=True)
                swap_app(target, os.path.join(unpacked, apps[0]))
            else:
                swap_file(target, path)
            self.log(f"CryptoPad {release['version']} is installed; starting it.", "success")
            self._set("restarting", 1.0)
            restart(target)
            on_restart()
        except (urllib.error.URLError, OSError, ValueError, subprocess.CalledProcessError) as e:
            self.log(f"The update failed: {e}", "error")
            self._set("failed", None, f"The update failed: {getattr(e, 'reason', e)}. Nothing was changed.")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def state(self) -> dict:
        target = install_target()
        with self.lock:
            return {
                "current": VERSION,
                "release": self.release,
                "checking": self.checking,
                "checked": self.checked_at,
                "problem": self.problem,
                "phase": self.phase,
                "progress": self.progress,
                "oneClick": not why_not_here(target),
                "whyNot": why_not_here(target),
                "auto": self.settings.get("check_updates") is not False,
            }
