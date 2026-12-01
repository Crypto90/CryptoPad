"""Play on the console: the controller CryptoPad reads, sent on to a PS5 or PS4 over Remote Play, or
to a ControlTogether game computer (controltogether-host, ``--target gc``), which pairs once with a PIN
shown on its own screen.

Only the controller goes to the console, with no picture coming back, and CryptoPad keeps drawing it
in OBS as before.

CryptoPad does not speak Remote Play itself. It starts **controltogether-pad**, a separate program
from ControlTogether (AGPL-3.0, https://github.com/Crypto90/ControlTogether), and talks to it over
standard input and output, one JSON object a line. CryptoPad is MIT and links none of its code; it
runs the program as it would run any other. The program's interface:

- ``discover [--host IP] [--timeout-ms N]`` prints ``console`` lines, then ``done``.
- ``register --host IP --target ps5|ps4`` takes the PIN and the account ID and prints ``registered``
  with the console's keys.
- ``wake --host IP --target …`` takes the registration key and prints ``woken``.
- ``play --host IP --target … [--dualsense]`` takes the keys, then a controller state a line, and
  prints ``connecting``, ``connected``, ``rumble``, ``triggers`` and ``quit``.

Secrets (the PIN, the console's keys) go as the first line of the program's input, never on its
command line. A failure is ``{"event": "error", "code", "message"}`` and an exit code other than 0.

The console's keys are kept in ``consoles.json`` in CryptoPad's data folder, readable by you only,
and never written to the log or sent to the panel.
"""

from __future__ import annotations

import collections
import ipaddress
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import threading
import time

from . import paths, psn

HELPER = "controltogether-pad" + (".exe" if sys.platform == "win32" else "")
HELPER_SOURCE = "https://github.com/Crypto90/ControlTogether"
STORE = "consoles.json"
TARGETS = ("ps5", "ps4")
STATES = ("ready", "standby", "unknown")
GC = "gc"                  # a ControlTogether game computer (controltogether-host): --target gc
GC_STATES = ("ready", "busy", "app_only")  # app_only: only the ControlTogether app is open, no service to pair
GC_PORT = 9413             # a game computer's port, unless its owner set another
HEX32 = re.compile(r"^[0-9a-f]{32}$")
MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
HEX = {"regist_key": 32, "rp_key": 32, "server_mac": 12}  # hex digits of the keys register prints
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: no black box for each run
STATE_KEYS = ("buttons", "l2", "r2", "lx", "ly", "rx", "ry")
PROTOCOL = 1               # controltogether-pad's --version "protocol" this CryptoPad speaks
LOG = "controltogether-pad.log"
INTENSITY = {"off": 0.0, "weak": 0.4, "medium": 0.7, "strong": 1.0}  # the console's vibration setting


class HelperError(Exception):
    def __init__(self, code: str, text: str):
        super().__init__(text)
        self.code = code
        self.text = text


# ------------------------------------------------------------------ the program

def helper_dir() -> str:
    """Where a build carries controltogether-pad (fetched by scripts/fetch_helper.py)."""
    return os.path.join(paths.resource_dir(), "helper")


def helper_release() -> dict:
    """Which ControlTogether release the bundled program comes from (helper/release.json)."""
    try:
        with open(os.path.join(helper_dir(), "release.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _search(base: str) -> str | None:
    if not os.path.isdir(base):
        return None
    for root, _dirs, files in os.walk(base, followlinks=True):
        if HELPER in files:
            return os.path.join(root, HELPER)
    return None


def _beside_program() -> list:
    """Where a person may have unzipped it by hand: next to CryptoPad (on a Mac, next to CryptoPad.app)."""
    places = [os.path.join(paths.program_dir(), HELPER)]
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        app = os.path.abspath(os.path.join(paths.program_dir(), "..", ".."))
        places.append(os.path.join(os.path.dirname(app), HELPER))
    return [p for p in places if os.path.isfile(p)]


def _runnable(path: str) -> str:
    """The program itself, or a copy that may run: a one-file build may unpack it without its x bit."""
    if sys.platform == "win32" or os.access(path, os.X_OK):
        return path
    try:
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        return path
    except OSError:
        pass
    folder = os.path.dirname(path)
    copy = os.path.join(paths.data_dir(), "pad-helper")
    shutil.copytree(folder, copy, dirs_exist_ok=True)
    target = os.path.join(copy, os.path.basename(path))
    os.chmod(target, os.stat(target).st_mode | stat.S_IXUSR)
    return target


def find_helper() -> list | None:
    """The command that starts controltogether-pad, or None when this build has none.

    ``CRYPTOPAD_PAD_HELPER`` names another one (a build of it, or a stand-in script for tests).
    """
    override = os.environ.get("CRYPTOPAD_PAD_HELPER")
    if override:
        if override.endswith(".py") and not getattr(sys, "frozen", False):
            return [sys.executable, override]
        return [override] if os.path.isfile(override) else None
    for found in [_search(helper_dir())] + _beside_program():
        if found:
            try:
                return [_runnable(found)]
            except OSError:
                return None
    return None


def _lines(text: str) -> list:
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out


def run(command: list, args: list, secret: dict | None = None, timeout: float = 20.0) -> list:
    """Runs the program once (discover, register, wake) and returns what it printed.

    Raises HelperError on its error line, a non-zero exit or no answer in time.
    """
    try:
        p = subprocess.Popen(command + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    except OSError as e:
        raise HelperError("start", f"The Remote Play program could not start ({e}).") from None
    try:
        out, err = p.communicate(json.dumps(secret) + "\n" if secret is not None else "", timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise HelperError("timeout", "The console did not answer in time.") from None
    events = _lines(out)
    for e in events:
        if e.get("event") == "error":
            raise HelperError(str(e.get("code") or "error"), str(e.get("message") or "Remote Play did not work."))
    if p.returncode != 0:
        last = [line for line in (err or "").splitlines() if line.strip()][-1:] or [""]
        raise HelperError("exit", f"Remote Play stopped (code {p.returncode}). {last[0][:200]}".strip())
    return events


class PlaySession:
    """``play``: the program kept running, the controller's states written to it, its news read back."""

    def __init__(self, command: list, host: str, target: str, keys: dict, dualsense: bool, on_event,
                 retry: int = 20, log_path: str | None = None, port: int = 0):
        args = ["play", "--host", host, "--target", target, "--retry-seconds", str(int(retry))]
        args += (["--port", str(int(port))] if port and port != GC_PORT else []) + (["--dualsense"] if dualsense else [])
        self.on_event = on_event
        self.cond = threading.Condition()
        self.wlock = threading.Lock()  # the writer thread, stop() and command() write to the same pipe
        self.latest = None
        self.sent = None
        self.closed = False
        self.log_file = None
        if log_path:
            try:  # the program's own log for people (never parsed), one session's worth
                self.log_file = open(log_path, "w", encoding="utf-8")
            except OSError:
                self.log_file = None
        try:
            self.p = subprocess.Popen(command + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                      bufsize=1, creationflags=NO_WINDOW)
        except OSError as e:
            raise HelperError("start", f"The Remote Play program could not start ({e}).") from None
        self._write(json.dumps(keys))
        threading.Thread(target=self._read, name="pad-helper-out", daemon=True).start()
        threading.Thread(target=self._read_log, name="pad-helper-err", daemon=True).start()
        threading.Thread(target=self._writer, name="pad-helper-in", daemon=True).start()

    def _write(self, line: str) -> bool:
        with self.wlock:
            try:
                self.p.stdin.write(line + "\n")
                self.p.stdin.flush()
                return True
            except (OSError, ValueError):
                return False

    def _read(self) -> None:
        for line in self.p.stdout:
            for event in _lines(line):
                self.on_event(event)
        code = self.p.wait()
        with self.cond:
            self.closed = True
            self.cond.notify_all()
        self.on_event({"event": "ended", "exit": code})

    def _read_log(self) -> None:
        for line in self.p.stderr:  # read always: a full pipe would stop the program
            if self.log_file:
                try:
                    self.log_file.write(line)
                    self.log_file.flush()
                except (OSError, ValueError):
                    pass
        if self.log_file:
            self.log_file.close()

    def _writer(self) -> None:
        while True:
            with self.cond:
                while not self.closed and (self.latest is None or self.latest == self.sent):
                    self.cond.wait(1.0)
                if self.closed:
                    return
                state = self.latest
            if not self._write(json.dumps(state, separators=(",", ":"))):
                return
            self.sent = state

    def send(self, pad: dict) -> None:
        """The controller's state, as the program wants it (only the newest waits to be written)."""
        state = {k: int(pad.get(k) or 0) for k in STATE_KEYS} if pad.get("connected") else dict.fromkeys(STATE_KEYS, 0)
        with self.cond:
            self.latest = state
            self.cond.notify_all()

    def command(self, line: dict) -> bool:
        """Another line for the program: {"login_pin": …} or {"cmd": "standby"}."""
        return self._write(json.dumps(line))

    def stop(self, wait: float = 3.0) -> None:
        with self.cond:
            self.closed = True
            self.cond.notify_all()
        self._write(json.dumps({"cmd": "stop"}))
        with self.wlock:
            try:
                self.p.stdin.close()
            except (OSError, ValueError):
                pass
        try:
            self.p.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            self.p.terminate()
            try:
                self.p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.p.kill()


class PairSession:
    """``pair``: a game computer shows a PIN on its own screen, and the program waits for it on stdin."""

    def __init__(self, command: list, host: str, port: int, on_event, log_path: str | None = None, app_id: str = ""):
        args = ["pair", "--host", host] + (["--port", str(int(port))] if port and port != GC_PORT else [])
        args += ["--app-id", app_id] if app_id else []  # who this computer is to it: pairing again replaces its entry
        self.on_event = on_event
        try:
            self.p = subprocess.Popen(command + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                      bufsize=1, creationflags=NO_WINDOW)
        except OSError as e:
            raise HelperError("start", f"The Remote Play program could not start ({e}).") from None
        threading.Thread(target=self._read, name="pad-pair-out", daemon=True).start()
        threading.Thread(target=_drain, args=(self.p.stderr, log_path), name="pad-pair-err", daemon=True).start()

    def _read(self) -> None:
        for line in self.p.stdout:
            for event in _lines(line):
                self.on_event(event)
        self.on_event({"event": "ended", "exit": self.p.wait()})

    def pin(self, pin: str) -> bool:
        try:
            self.p.stdin.write(json.dumps({"pin": pin}) + "\n")
            self.p.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def cancel(self) -> None:
        try:
            self.p.stdin.write(json.dumps({"cmd": "stop"}) + "\n")
            self.p.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            self.p.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            self.p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.p.kill()


def _drain(stream, log_path: str | None) -> None:
    """The program's log for people: to a file, never parsed, always read (a full pipe would stop it)."""
    out = None
    if log_path:
        try:
            out = open(log_path, "w", encoding="utf-8")
        except OSError:
            out = None
    for line in stream:
        if out:
            try:
                out.write(line)
                out.flush()
            except (OSError, ValueError):
                pass
    if out:
        out.close()


def _mac_major() -> int:
    try:
        return int(platform.mac_ver()[0].split(".")[0])
    except (ValueError, IndexError):
        return 0


def check_version(command: list) -> dict:
    """Whether this program speaks the protocol CryptoPad knows (1), and its version."""
    if sys.platform == "darwin" and 0 < _mac_major() < 15:
        return {"state": "unusable", "version": "",
                "text": "Remote Play needs macOS 15 or newer: this Mac has macOS " + platform.mac_ver()[0] + "."}
    try:
        events = run(command, ["--version"], timeout=10)
    except HelperError as e:
        return {"state": "unusable", "version": "", "text": f"The Remote Play program does not run on this computer: {e.text}"}
    v = next((e for e in events if e.get("event") == "version"), {})
    if v.get("protocol") != PROTOCOL:
        return {"state": "unusable", "version": str(v.get("version") or ""),
                "text": "This Remote Play program speaks another protocol than this CryptoPad: update CryptoPad."}
    return {"state": "ok", "version": str(v.get("version") or ""), "text": ""}


LOCAL_NETWORK = "On a Mac, allow CryptoPad under System Settings › Privacy & Security › Local Network."
SCREEN_ON = "Turn on the game computer's TV or screen: an older game computer needs it on to play."


def _system() -> str:
    return sys.platform


def _and(text: str, hint: str) -> str:
    text = text.strip()
    return (text if text.endswith((".", "!", "?")) else text + ".") + " " + hint


def explain(code: str, text: str) -> str:
    """The program's message as it is (it names the cause), with what to do where CryptoPad knows more."""
    if code in ("network", "no_answer", "local_network") and _system() == "darwin":
        # macOS's Local Network privacy: the program's packets go out, the answers are filtered away
        return _and(text, LOCAL_NETWORK)
    if code == "network" and _system() == "win32":
        return _and(text, "If Windows asked about the firewall, allow controltogether-pad on private networks.")
    if code == "cannot_share":
        return _and(text, SCREEN_ON)
    return text


# ------------------------------------------------------------------ your consoles

def clean_host(text) -> str:
    """An address typed in: an IP address or a plain host name, nothing else."""
    text = (text or "").strip() if isinstance(text, str) else ""
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        pass
    return text if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?", text) else ""


def gc_key(value) -> str:
    """A game computer's identity in CryptoPad: "gc-" and its id (32 hex digits, the same at every address)."""
    bare = str(value or "").strip().lower()
    return "gc-" + bare if HEX32.match(bare) else ""


def clean_macs(values) -> list:
    """The Wake-on-LAN addresses a game computer gives, as aa:bb:cc:dd:ee:ff."""
    out = []
    for v in values if isinstance(values, list) else []:
        hexes = re.sub(r"[^0-9a-f]", "", str(v).lower())
        mac = ":".join(hexes[i:i + 2] for i in range(0, 12, 2)) if len(hexes) == 12 else ""
        if MAC.match(mac) and mac not in out:
            out.append(mac)
    return out[:8]


def clean_port(value) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError):
        return 0
    return port if 0 < port < 65536 else 0


def console_key(value) -> str:
    """A console's identity: its MAC address (the discovery's id, the registration's server_mac), bare hex."""
    return re.sub(r"[^0-9a-f]", "", str(value or "").lower())


class Consoles:
    """Finding, linking, waking and playing on consoles, and what the panel shows of it."""

    def __init__(self, log=lambda text, level="info": None, changed=lambda: None,
                 rumble=lambda left, right, hold=True: None, led=lambda r, g, b: None,
                 find=find_helper, folder: str | None = None):
        self.log = log
        self.changed = changed
        self.rumble = rumble       # the console's rumble (hold) and haptics (a short pulse) on your controller
        self.led = led             # the light bar colour the game wants
        self.find = find
        self.path = os.path.join(folder or paths.data_dir(), STORE)
        self.log_path = os.path.join(folder or paths.data_dir(), LOG)
        self.version = {"state": "checking", "version": "", "text": ""}
        self.version_of = None     # the command the version was asked of
        self.quit = None           # this session's quit line
        self.failure = None        # this session's error line
        self.pin_wanted = None     # the console asks for its user's passcode: {"incorrect": bool}
        self.scale = 1.0           # the console's vibration setting
        self.warned = False
        self.detail = ""           # the library's last words, logged once
        self.resting = False       # Rest mode was asked: the end that follows is yours
        self.lock = threading.RLock()
        self.busy = ""             # what runs now: "", "finding", "linking", "waking"
        self.found = {}            # key -> {"host", "name", "target", "state"}, from the last search
        self.session = None
        self.status = "idle"       # idle, waking, connecting, playing
        self.playing = ""          # the key of the console played on
        self.text = ""             # the last news for the panel
        self.ended = ""            # why the last playing ended, when not by your Stop
        self.stopping = False      # Stop was pressed: the end that follows is yours
        self.duid = psn.new_duid()
        self.pairing = None        # a game computer being paired: {"key", "name", "stage", "session"}
        self.waiting_for = ""      # a game computer starts: "picture", "choice" (somebody there chooses), "mode_switch"
        self.busy_with = ""        # a game computer is busy with another app: take over, or give up
        self.pads = None           # how many controllers a game computer could plug in: {"count", "problem"}
        self.game = ""
        self.pair_result = None    # how the last pairing ended: {"ok", "text"}
        self.data = self._load()

    # -------------------------------------------------------------- the file with the keys

    def _load(self) -> dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        consoles = data.get("consoles") if isinstance(data.get("consoles"), dict) else {}
        account = data.get("account_id") if psn.looks_like_account_id(data.get("account_id") or "") else ""
        out = {"account_id": account, "consoles": {k: v for k, v in consoles.items() if isinstance(v, dict)}}
        if HEX32.match(str(data.get("app_id") or "")):
            out["app_id"] = data["app_id"]  # who CryptoPad is to game computers (pair --app-id)
        return out

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    # -------------------------------------------------------------- what the panel sees (no keys)

    def state(self) -> dict:
        with self.lock:
            linked = self.data["consoles"]
            keys = list(self.found) + [k for k in linked if k not in self.found]
            rows = []
            for key in keys:
                f = self.found.get(key, {})
                c = linked.get(key, {})
                target = f.get("target") or c.get("target") or "ps5"
                row = {"key": key, "name": f.get("name") or c.get("nickname") or c.get("host") or
                       ("Game computer" if target == GC else "PlayStation"),
                       "target": target, "host": f.get("host") or c.get("host", ""),
                       "state": f.get("state", "unseen"), "linked": key in linked}
                if target == GC:
                    row.update({"kind": f.get("kind") or c.get("kind", ""), "system": f.get("system") or c.get("system", ""),
                                "busyWith": f.get("busy_with", ""), "game": f.get("game", ""), "version": f.get("version", ""),
                                "canWake": bool(f.get("wake") or c.get("wake"))})
                rows.append(row)
            release = helper_release()
            command = self.find()
            if command is None:
                helper = {"state": "missing", "version": "", "text": ""}
            else:
                if self.version_of != tuple(command):
                    self.version_of = tuple(command)
                    self.version = {"state": "checking", "version": "", "text": ""}
                    threading.Thread(target=self._check, args=(command,), name="pad-helper-version", daemon=True).start()
                helper = self.version
            return {
                "helper": helper["state"] in ("ok", "checking"),
                "helperState": helper["state"],
                "helperText": helper["text"],
                "helperVersion": helper["version"],
                "helperRelease": release.get("tag", ""),
                "source": HELPER_SOURCE + ("/tree/" + release["tag"] if release.get("tag") else ""),
                "account": bool(self.data["account_id"]),
                "loginUrl": psn.login_url(self.duid),
                "consoles": rows,
                "busy": self.busy,
                "status": self.status,
                "playing": self.playing,
                "playingName": next((r["name"] for r in rows if r["key"] == self.playing), ""),
                "text": self.text,
                "ended": self.ended,
                "system": sys.platform,
                "pairing": {k: self.pairing.get(k) for k in ("key", "name", "stage", "wrong", "onScreen", "seconds")}
                if self.pairing else None,
                "waitingFor": self.waiting_for,
                "busyWith": self.busy_with,
                "pads": self.pads,
                "game": self.game,
                "pairResult": self.pair_result,
                "pinWanted": self.pin_wanted is not None,
                "pinIncorrect": bool(self.pin_wanted and self.pin_wanted.get("incorrect")),
            }

    def _check(self, command: list) -> None:
        result = check_version(command)
        with self.lock:
            if self.version_of == tuple(command):
                self.version = result
        if result["state"] != "ok":
            self.log(result["text"], "warn")
        self.changed()

    def _news(self, text: str, level: str = "info", status: str | None = None) -> None:
        with self.lock:
            self.text = text
            if status is not None:
                self.status = status
        if text:
            self.log(text, level)
        self.changed()

    def _helper(self) -> list:
        command = self.find()
        if not command:
            raise HelperError("missing", "This CryptoPad has no Remote Play program (controltogether-pad).")
        return command

    def _start(self, busy: str) -> None:
        with self.lock:
            if self.busy:
                raise HelperError("busy", "One thing at a time: CryptoPad is still " + self.busy + ".")
            self.busy = busy
        self.changed()

    def _done(self) -> None:
        with self.lock:
            self.busy = ""
        self.changed()

    # -------------------------------------------------------------- the account

    def link_account(self, pasted, opener=None) -> dict:
        """The address PlayStation's sign-in ended on, or an account ID as ControlTogether shows it."""
        pasted = (pasted or "").strip() if isinstance(pasted, str) else ""
        try:
            if psn.looks_like_account_id(pasted):
                account = pasted
            else:
                account = psn.account_id_from_redirect(pasted, **({"opener": opener} if opener else {}))
        except psn.SignInError as e:
            return {"ok": False, "text": str(e)}
        with self.lock:
            self.data["account_id"] = account
            self._save()
            self.duid = psn.new_duid()
        self._news("Your PlayStation account is linked: now link a console.", "success")
        return {"ok": True, "text": "Linked. Now link a console below."}

    # -------------------------------------------------------------- finding, linking, waking

    def discover(self, host: str = "") -> dict:
        if host and not clean_host(host):
            return {"ok": False, "text": "That is not an address: type the console's IP address, such as 192.168.1.20."}
        try:
            self._start("looking for consoles")
        except HelperError as e:
            return {"ok": False, "text": e.text}
        try:
            args = ["discover", "--timeout-ms", "2000"] + (["--host", clean_host(host)] if host else [])
            events = run(self._helper(), args, timeout=15)
        except HelperError as e:
            return {"ok": False, "text": explain(e.code, e.text)}
        finally:
            self._done()
        # On a Mac without Local Network access the program hears no answer and says so
        filtered = any(e.get("event") == "warning" and e.get("code") == "local_network" for e in events)
        found = {}
        for e in events:
            host = clean_host(e.get("host"))
            if e.get("event") == "game_computer" and host and gc_key(e.get("id")):
                found[gc_key(e.get("id"))] = {
                    "host": host, "port": clean_port(e.get("port")) or GC_PORT,
                    "name": str(e.get("name") or "Game computer")[:60], "target": GC, "id": str(e.get("id")).lower(),
                    "kind": _word(e.get("kind")), "system": _word(e.get("system")), "version": _word(e.get("version")),
                    # a state not known yet: shown, not playable
                    "state": e["state"] if e.get("state") in GC_STATES else "unknown",
                    "busy_with": str(e.get("busy_with") or "")[:80], "game": str(e.get("game") or "")[:80],
                    "wake": clean_macs(e.get("wake"))}
                continue
            if e.get("event") != "console" or e.get("target") not in TARGETS or not host:
                continue
            key = console_key(e.get("id")) or host
            found[key] = {"host": host, "name": str(e.get("name") or "PlayStation")[:60],
                          "target": e["target"], "state": e["state"] if e.get("state") in STATES else "unknown"}
        with self.lock:
            if not host:
                self.found = {}
            self.found.update(found)
            changed = False
            for key, f in found.items():
                c = self.data["consoles"].get(key)
                if not c:
                    continue
                news = {"host": f["host"]}  # it got another address
                if f["target"] == GC:
                    news.update({"port": f["port"], "kind": f["kind"], "system": f["system"]})
                    if f["wake"]:
                        news["wake"] = f["wake"]
                if any(c.get(k) != v for k, v in news.items()):
                    c.update(news)
                    changed = True
            if changed:
                self._save()
        self.changed()
        if not found:
            text = ("Nothing answered. Is the console on, or in rest mode with Remote Play allowed? Does the game "
                    "computer run ControlTogether's service? Or type its address.")
            if filtered or _system() == "darwin":
                text = _and(text, LOCAL_NETWORK)
            return {"ok": False, "text": text, "localNetwork": filtered}
        names = ", ".join(f["name"] for f in found.values())
        return {"ok": True, "text": f"Found: {names}."}

    def register(self, key: str, pin) -> dict:
        pin = re.sub(r"\s", "", pin or "") if isinstance(pin, str) else ""
        with self.lock:
            f = self.found.get(key)
            account = self.data["account_id"]
        if not f:
            return {"ok": False, "text": "Find the console first."}
        if not account:
            return {"ok": False, "text": "Link your PlayStation account first."}
        if not re.fullmatch(r"\d{8}", pin):
            return {"ok": False, "text": "The PIN is the 8 digits the console shows."}
        try:
            self._start("linking " + f["name"])
        except HelperError as e:
            return {"ok": False, "text": e.text}
        try:
            events = run(self._helper(), ["register", "--host", f["host"], "--target", f["target"]],
                         secret={"pin": pin, "account_id": account}, timeout=75)
        except HelperError as e:
            hint = (" Check the PIN the console shows now, and that the account signed in on the console is the one "
                    "you linked above." if e.code == "register_failed" else "")
            return {"ok": False, "text": f"{f['name']} was not linked: {explain(e.code, e.text)}{hint}"}
        finally:
            self._done()
        got = next((e for e in events if e.get("event") == "registered"), None)
        needed = ("regist_key", "rp_key", "rp_key_type", "server_mac")
        if not got or any(got.get(k) in (None, "") for k in needed) or not all(
                re.fullmatch(r"[0-9a-fA-F]{%d}" % n, str(got.get(k))) for k, n in HEX.items()):
            return {"ok": False, "text": f"{f['name']} sent no keys CryptoPad can use. Try linking again."}
        new_key = console_key(got["server_mac"]) or key
        with self.lock:
            self.data["consoles"][new_key] = {
                "host": f["host"], "target": f["target"], "nickname": str(got.get("nickname") or f["name"])[:60],
                "server_mac": str(got["server_mac"]), "regist_key": str(got["regist_key"]), "rp_key": str(got["rp_key"]),
                "rp_key_type": int(got["rp_key_type"]), "linked_at": int(time.time())}
            if new_key != key:
                self.found[new_key] = self.found.pop(key)
            self._save()
        self._news(f"{f['name']} is linked: it can be played on now.", "success")
        return {"ok": True, "text": f"{f['name']} is linked."}

    def _linked(self, key: str) -> tuple:
        with self.lock:
            c = self.data["consoles"].get(key)
            f = self.found.get(key, {})
        if not c:
            raise HelperError("unknown", "Link this console first.")
        default = "the game computer" if c.get("target") == GC else "the console"
        return c, f.get("host") or c["host"], f.get("name") or c.get("nickname") or default

    def _wake_args(self, c: dict, host: str) -> tuple:
        """The program's arguments and first line for waking: a console's key, or a computer's Wake-on-LAN addresses."""
        if c.get("target") == GC:
            macs = clean_macs(c.get("wake"))
            if not macs:
                raise HelperError("no_wake", "This game computer gave no address to wake it with: switch it on by hand.")
            return ["wake", "--target", GC, "--host", host] + [a for m in macs for a in ("--mac", m)], None
        return ["wake", "--host", host, "--target", c["target"]], {"regist_key": c["regist_key"]}

    def wake(self, key: str) -> dict:
        try:
            c, host, name = self._linked(key)
            self._start("waking " + name)
        except HelperError as e:
            return {"ok": False, "text": e.text}
        try:
            args, secret = self._wake_args(c, host)
            run(self._helper(), args, secret=secret, timeout=15)
        except HelperError as e:
            return {"ok": False, "text": f"{name} did not wake: {explain(e.code, e.text)}"}
        finally:
            self._done()
        self._news(f"{name} is waking up.", "info")
        return {"ok": True, "text": f"{name} is waking up: it takes 10 to 30 seconds."
                if c.get("target") != GC else f"{name} is woken: give it a moment to start."}

    def forget(self, key: str) -> dict:
        with self.lock:
            if self.playing == key and self.session:
                return {"ok": False, "text": "Stop playing on it first."}
            gone = self.data["consoles"].pop(key, None)
            if gone:
                self._save()
        self.changed()
        again = "Pair it again" if gone and gone.get("target") == GC else "Link it again"
        return {"ok": bool(gone), "text": f"Forgotten on this computer. {again} to play on it." if gone else "Not linked."}

    # -------------------------------------------------------------- pairing a game computer

    def pair(self, key: str) -> dict:
        """Starts pairing: the game computer shows a PIN on its own screen, then pair_pin() sends it."""
        with self.lock:
            f = self.found.get(key)
            if self.pairing:
                return {"ok": False, "text": "Already pairing with " + self.pairing["name"] + "."}
        if not f or f.get("target") != GC:
            return {"ok": False, "text": "Find the game computer first."}
        if f["state"] == "app_only":
            return {"ok": False, "text": f"Only the ControlTogether app is open on {f['name']}: set it up as a game "
                                         "computer there first (controltogether-host)."}
        if f["state"] not in GC_STATES:
            return {"ok": False, "text": f"{f['name']} is not ready to pair. Update CryptoPad, or try again later."}
        try:
            command = self._helper()
            self._start("pairing with " + f["name"])
        except HelperError as e:
            return {"ok": False, "text": e.text}
        with self.lock:
            self.pair_result = None
            self.pairing = {"key": key, "name": f["name"], "stage": "asking", "found": dict(f), "command": command,
                            "wrong": False, "tries": 0}
        try:
            self._pair_session()
        except HelperError as e:
            with self.lock:
                self.pairing = None
            self._done()
            return {"ok": False, "text": e.text}
        return {"ok": True, "text": f"Asking {f['name']} to show a PIN…"}

    def _pair_session(self) -> None:
        """One run of pair: shows the PIN (the same one again after a wrong try) and waits for it."""
        pairing = self.pairing
        f = pairing["found"]
        session = PairSession(pairing["command"], f["host"], f["port"], lambda event: self._pair_event(pairing, event),
                              log_path=self.log_path, app_id=self.data.get("app_id", ""))
        with self.lock:
            pairing["session"] = session
            pairing["tries"] += 1
        timer = threading.Timer(330, lambda: self._pair_timeout(session))
        timer.daemon = True  # never holds CryptoPad open when it quits
        timer.start()
        self.changed()

    def pair_pin(self, pin) -> dict:
        pin = re.sub(r"\s", "", pin) if isinstance(pin, str) else ""
        with self.lock:
            pairing = self.pairing
        if not pairing or pairing["stage"] != "pin" or not pairing.get("session"):
            return {"ok": False, "text": "No PIN is asked now."}
        if not re.fullmatch(r"\d{8}", pin):
            return {"ok": False, "text": f"The PIN is the 8 digits {pairing['name']} shows on its screen."}
        if not pairing["session"].pin(pin):
            return {"ok": False, "text": "The pairing is gone: start it again."}
        with self.lock:
            pairing["stage"] = "checking"
        self.changed()
        return {"ok": True, "text": "Checking the PIN…"}

    def pair_cancel(self) -> dict:
        with self.lock:
            pairing = self.pairing
            if pairing:
                pairing["cancelled"] = True
        if pairing and pairing.get("session"):
            pairing["session"].cancel()
        return {"ok": True, "text": "Not paired."}

    def _pair_timeout(self, session) -> None:
        with self.lock:
            pairing = self.pairing
        if pairing and pairing.get("session") is session:
            pairing["timed_out"] = True
            session.cancel()

    def _pair_event(self, pairing: dict, event: dict) -> None:
        kind = event.get("event")
        with self.lock:
            if self.pairing is not pairing:
                return
        name = pairing["name"]
        if kind == "pin_shown":
            with self.lock:
                pairing.update(stage="pin", onScreen=event.get("on_screen") is not False,
                               seconds=int(event.get("seconds") or 300))
            self._news(f"{name} shows a PIN on its screen: enter it here." if pairing["onScreen"] else
                       f"{name} has no screen: run controltogether-host pair in a terminal there to see the PIN.")
        elif kind == "paired":
            got = {k: str(event.get(k) or "").lower() for k in ("id", "app_id", "pair_key")}
            if not (HEX32.match(got["id"]) and HEX32.match(got["app_id"]) and re.fullmatch(r"[0-9a-f]{64}", got["pair_key"])):
                pairing["result"] = {"ok": False, "text": f"{name} sent no keys CryptoPad can use. Pair again."}
                return
            f = pairing["found"]
            new_key = gc_key(got["id"])
            with self.lock:
                self.data["consoles"][new_key] = {
                    "target": GC, "host": clean_host(event.get("host")) or f["host"],
                    "port": clean_port(event.get("port")) or f["port"], "nickname": str(event.get("name") or name)[:60],
                    "kind": _word(event.get("kind")) or f["kind"], "system": f["system"], "wake": f["wake"], **got,
                    "linked_at": int(time.time())}
                self.data.setdefault("app_id", got["app_id"])  # the first one: who CryptoPad is to every game computer
                if new_key != pairing["key"] and pairing["key"] in self.found:
                    self.found[new_key] = self.found.pop(pairing["key"])
                self._save()
            pairing["result"] = {"ok": True, "text": f"Paired with {name}: it can be played on now."}
        elif kind == "error":
            code = str(event.get("code") or "")
            if code == "wrong_pin" and not pairing.get("cancelled"):
                pairing["again"] = True  # the same PIN stays up there, for a few more tries
                return
            text = {
                "no_answer": explain("no_answer", f"{name} does not answer. Is its game computer service running, and "
                                                  "is it on this network?"),
                "app_only": f"Only the ControlTogether app is open on {name}: set it up as a game computer there first.",
                "pin_expired": f"{name}'s PIN has run out. Pair again for a new one.",
                "too_many_tries": f"The PIN was wrong too often. Pair again for a new one on {name}'s screen.",
                "cancelled": "Not paired.",
            }.get(code) or explain(code, str(event.get("message") or "The pairing did not work."))
            pairing["result"] = {"ok": False, "text": text}
            if event.get("detail"):
                self.log(f"Pairing ({code}): {str(event['detail'])[:300]}", "warn")
        elif kind == "ended":
            if pairing.pop("again", False) and not pairing.get("cancelled"):
                with self.lock:
                    pairing.update(stage="asking", wrong=True)
                try:
                    self._pair_session()  # pair again: it shows the same PIN, CryptoPad asks for it again
                    return
                except HelperError as e:
                    pairing["result"] = {"ok": False, "text": e.text}
            result = pairing.get("result")
            done = bool(result and result["ok"])
            if pairing.get("cancelled") and not done:  # yours: whatever the program said about it
                result = {"ok": False, "text": "Not paired."}
            elif pairing.get("timed_out") and not done:
                result = {"ok": False, "text": f"No PIN for {name} came in five minutes. Pair again."}
            elif not result:
                result = {"ok": False, "text": f"The pairing with {name} stopped. Pair again."}
            with self.lock:
                self.pairing = None
                self.pair_result = result
                self.busy = ""
            self._news(result["text"], "success" if result["ok"] else ("info" if pairing.get("cancelled") else "warn"))

    # -------------------------------------------------------------- playing

    def play(self, key: str, dualsense: bool = False) -> dict:
        with self.lock:
            if self.session or self.status != "idle":
                return {"ok": False, "text": "Already playing: stop first."}
        try:
            c, host, name = self._linked(key)
            command = self._helper()
        except HelperError as e:
            return {"ok": False, "text": e.text}
        with self.lock:
            self.playing = key
            self.ended = ""
            self.stopping = self.resting = self.warned = False
            self.quit = self.failure = self.pin_wanted = self.pads = None
            self.detail = self.waiting_for = self.busy_with = self.game = ""
            self.scale = 1.0
            if c.get("target") == GC:
                asleep = key not in self.found and bool(clean_macs(c.get("wake")))  # not seen: maybe asleep
                dualsense = False  # the game computer plugs in an Xbox 360 pad
            else:
                asleep = self.found.get(key, {}).get("state") == "standby"
        self._news(f"Waking {name}…" if asleep else f"Connecting to {name}…", status="waking" if asleep else "connecting")
        threading.Thread(target=self._play, args=(command, key, c, host, name, asleep, dualsense),
                         name="console-play", daemon=True).start()
        return {"ok": True, "text": ""}

    def _play(self, command, key, c, host, name, asleep, dualsense) -> None:
        try:
            if asleep:
                # Woken, it refuses the first connections: play tries again for a while by itself
                args, secret = self._wake_args(c, host)
                run(command, args, secret=secret, timeout=15)
            if c.get("target") == GC:
                keys = {k: c[k] for k in ("id", "app_id", "pair_key")}
            else:
                keys = {k: c[k] for k in ("regist_key", "rp_key", "server_mac", "rp_key_type")}
            with self.lock:
                if self.status not in ("waking", "connecting"):
                    return  # stopped meanwhile
                self.session = PlaySession(command, host, c["target"], keys, dualsense,
                                           lambda event: self._event(key, name, event),
                                           retry=(90 if c.get("target") == GC else 45) if asleep else 20,
                                           log_path=self.log_path,
                                           port=clean_port(c.get("port")) if c.get("target") == GC else 0)
        except HelperError as e:
            with self.lock:
                self.playing = ""
                if self.status == "idle":
                    return  # stopped meanwhile
                self.ended = explain(e.code, e.text)
            self._news(self.ended, "error", status="idle")

    def _scaled(self, event: dict) -> tuple:
        return round(_byte(event.get("left")) * self.scale), round(_byte(event.get("right")) * self.scale)

    def _event(self, key: str, name: str, event: dict) -> None:
        kind = event.get("event")
        if kind == "connecting":
            if self.status not in ("waking", "connecting"):
                self._news(f"Connecting to {name}…", status="connecting")
        elif kind == "waiting":
            what = str(event.get("for") or "picture")
            with self.lock:
                self.waiting_for, self.busy_with = what, ""
            text = {"choice": f"Somebody at {name} has to choose on its screen what to share: walk over and choose.",
                    "mode_switch": f"{name} switches between Game Mode and Desktop Mode…"}.get(what, f"{name} starts…")
            self._news(text, "warn" if what == "choice" else "info")
        elif kind == "busy":
            with self.lock:
                self.busy_with = str(event.get("busy_with") or event.get("text") or "another app")[:80]
            self._news(f"{name} is busy: {self.busy_with} plays there. Take over, or leave it to them.", "warn")
        elif kind in ("connected", "pads"):
            with self.lock:
                self.pin_wanted = None
                self.waiting_for = self.busy_with = ""
                if kind == "connected" and event.get("game"):
                    self.game = str(event["game"])[:80]
                count = event.get("pads") if kind == "connected" else event.get("count")
                if count is not None:
                    self.pads = {"count": _byte(count), "problem": str(event.get("pads_problem") or event.get("problem") or "")[:200]}
            if kind == "pads":
                self.changed()
            elif self.pads and self.pads["count"] == 0:
                self._news(f"Playing on {name}, but it could not plug in a controller: "
                           f"{self.pads['problem'] or 'no game there sees one'}.", "warn", status="playing")
            else:
                self._news(f"Playing on {name}: your controller goes there, OBS keeps showing it.", "success",
                           status="playing")
        elif kind == "nickname":
            nickname = str(event.get("nickname") or "")[:60]
            with self.lock:
                c = self.data["consoles"].get(key)
                if nickname and c and c.get("nickname") != nickname:
                    c["nickname"] = nickname
                    self._save()
        elif kind == "rumble":
            self.rumble(*self._scaled(event), True)
        elif kind == "haptics":
            self.rumble(*self._scaled(event), False)
        elif kind == "haptic_intensity":
            self.scale = INTENSITY.get(event.get("level"), 1.0)
        elif kind == "led":
            self.led(_byte(event.get("r")), _byte(event.get("g")), _byte(event.get("b")))
        elif kind == "login_pin_request":
            with self.lock:
                self.pin_wanted = {"incorrect": bool(event.get("incorrect"))}
            self._news(f"{name} asks for your passcode." if not event.get("incorrect")
                       else f"{name} did not take that passcode.", "warn")
        elif kind == "warning" and event.get("code") == "local_network":
            self.log(explain("local_network", str(event.get("message") or "Nothing answered on the network.")), "warn")
        elif kind == "warning":
            if not self.warned:  # one is enough to know; CryptoPad's own lines should never cause it
                self.warned = True
                self.log(f"Remote Play skipped a line: {event.get('message') or event.get('code')}", "warn")
        elif kind in ("quit", "error"):
            with self.lock:
                if kind == "quit":
                    self.quit = event
                else:
                    self.failure = event
            detail = str(event.get("detail") or "")[:300]
            if detail and detail != self.detail:  # quit and error of one ending carry the same
                self.detail = detail
                self.log(f"Remote Play ({event.get('reason') or event.get('code')}): {detail}", "warn")
        elif kind == "ended":
            self._ended(name, event)

    def _ended(self, name: str, event: dict) -> None:
        self.rumble(0, 0, True)
        with self.lock:
            was, by_you, resting = self.status, self.stopping, self.resting
            quit, failure = self.quit or {}, self.failure or {}
            self.session = None
            self.playing = ""
            self.status = "idle"
            self.stopping = self.resting = False
            self.pin_wanted = None
            self.waiting_for = self.busy_with = ""
        reason = quit.get("reason") or failure.get("code") or ""
        if resting:
            text, level, ended = f"{name} went to rest mode.", "info", ""
        elif by_you or reason == "stopped":
            text, level, ended = f"Stopped playing on {name}.", "info", ""
        elif reason == "console_shutdown":
            text = f"{name} went to rest mode or was turned off."
            level, ended = "warn", text
        elif quit.get("text") or failure.get("message"):
            text = explain(reason, f"{name}: " + str(quit.get("text") or failure.get("message")))
            level, ended = "error", text
        elif was in ("waking", "connecting"):
            text = f"{name} could not be reached for playing."
            level, ended = "error", text
        elif event.get("exit") not in (0, None):
            text = f"The connection to {name} broke off."
            level, ended = "warn", text
        else:
            text = f"{name} ended the connection."
            level, ended = "warn", text
        with self.lock:
            self.ended = ended
        self._news(text, level)

    def login_pin(self, pin) -> dict:
        """The passcode of the console's user, when it asks for it (never kept, never logged)."""
        pin = re.sub(r"\s", "", pin) if isinstance(pin, str) else ""
        with self.lock:
            session, wanted = self.session, self.pin_wanted
        if session is None or wanted is None:
            return {"ok": False, "text": "The console asks for no passcode now."}
        if not re.fullmatch(r"\d{4,8}", pin):
            return {"ok": False, "text": "The passcode is the digits you enter on the console to sign in."}
        if not session.command({"login_pin": pin}):
            return {"ok": False, "text": "The connection is gone."}
        with self.lock:
            self.pin_wanted = None
        self.changed()
        return {"ok": True, "text": "Sent to the console."}

    def take_over(self) -> dict:
        """A game computer busy with another app: this one takes over (that app's session ends)."""
        with self.lock:
            session, busy = self.session, self.busy_with
        if session is None or not busy:
            return {"ok": False, "text": "Nothing to take over now."}
        if not session.command({"cmd": "take_over"}):
            return {"ok": False, "text": "The connection is gone."}
        with self.lock:
            self.busy_with = ""
        self._news("Taking over…")
        return {"ok": True, "text": "Taking over…"}

    def standby(self) -> dict:
        """Puts the console into rest mode; the session ends with it."""
        with self.lock:
            session = self.session
            if session is None or self.status != "playing":
                return {"ok": False, "text": "Not playing now."}
            if self.data["consoles"].get(self.playing, {}).get("target") == GC:
                return {"ok": False, "text": "A game computer has no rest mode."}
            self.resting = True
        if not session.command({"cmd": "standby"}):
            return {"ok": False, "text": "The connection is gone."}
        return {"ok": True, "text": "The console goes to rest mode."}

    def feed(self, pad: dict) -> None:
        """Each new state of the controller you hold (never the demo's), while playing."""
        session = self.session
        if session is not None:
            session.send(pad)

    def stop(self) -> dict:
        with self.lock:
            session = self.session
            self.stopping = session is not None
            waiting = self.status in ("waking", "connecting") and session is None
            if waiting:
                self.status = "idle"
                self.playing = ""
        if session is not None:
            session.stop()
        elif waiting:
            self._news("Stopped.", status="idle")
        return {"ok": True, "text": "Stopped: the controller is yours alone again."}


def _word(v) -> str:
    """A short plain word from the program (a kind, a system, a version), nothing else."""
    return re.sub(r"[^A-Za-z0-9._ -]", "", str(v or ""))[:32]


def _byte(v) -> int:
    try:
        return max(0, min(255, int(v)))
    except (TypeError, ValueError):
        return 0
