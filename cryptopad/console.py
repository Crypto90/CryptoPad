"""Play on the console: the controller CryptoPad reads, sent on to a PS5 or PS4 over Remote Play.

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
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: no black box for each run
STATE_KEYS = ("buttons", "l2", "r2", "lx", "ly", "rx", "ry")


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
    beside = os.path.join(paths.program_dir(), HELPER)  # put next to CryptoPad by hand
    for found in (_search(helper_dir()), beside if os.path.isfile(beside) else None):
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

    def __init__(self, command: list, host: str, target: str, keys: dict, dualsense: bool, on_event):
        args = ["play", "--host", host, "--target", target] + (["--dualsense"] if dualsense else [])
        self.on_event = on_event
        self.errors = collections.deque(maxlen=20)  # the program's own log, for a failure's text
        self.cond = threading.Condition()
        self.wlock = threading.Lock()  # the writer thread and stop() write to the same pipe
        self.latest = None
        self.sent = None
        self.closed = False
        try:
            self.p = subprocess.Popen(command + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                      bufsize=1, creationflags=NO_WINDOW)
        except OSError as e:
            raise HelperError("start", f"The Remote Play program could not start ({e}).") from None
        self._write(json.dumps(keys))
        threading.Thread(target=self._read, name="pad-helper-out", daemon=True).start()
        threading.Thread(target=self._read_errors, name="pad-helper-err", daemon=True).start()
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
        self.on_event({"event": "ended", "exit": code, "log": list(self.errors)[-1:]})

    def _read_errors(self) -> None:
        for line in self.p.stderr:
            if line.strip():
                self.errors.append(line.strip()[:300])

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


# ------------------------------------------------------------------ your consoles

def clean_host(text) -> str:
    """An address typed in: an IP address or a plain host name, nothing else."""
    text = (text or "").strip() if isinstance(text, str) else ""
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        pass
    return text if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?", text) else ""


def console_key(value) -> str:
    """A console's identity: its MAC address (the discovery's id, the registration's server_mac), bare hex."""
    return re.sub(r"[^0-9a-f]", "", str(value or "").lower())


class Consoles:
    """Finding, linking, waking and playing on consoles, and what the panel shows of it."""

    def __init__(self, log=lambda text, level="info": None, changed=lambda: None, rumble=lambda left, right: None,
                 find=find_helper, folder: str | None = None):
        self.log = log
        self.changed = changed
        self.rumble = rumble
        self.find = find
        self.path = os.path.join(folder or paths.data_dir(), STORE)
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
        return {"account_id": account, "consoles": {k: v for k, v in consoles.items() if isinstance(v, dict)}}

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
                rows.append({"key": key, "name": f.get("name") or c.get("nickname") or c.get("host") or "PlayStation",
                             "target": f.get("target") or c.get("target") or "ps5", "host": f.get("host") or c.get("host", ""),
                             "state": f.get("state", "unseen"), "linked": key in linked})
            release = helper_release()
            return {
                "helper": self.find() is not None,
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
            }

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
            return {"ok": False, "text": e.text}
        finally:
            self._done()
        found = {}
        for e in events:
            if e.get("event") != "console" or e.get("target") not in TARGETS or not clean_host(e.get("host")):
                continue
            key = console_key(e.get("id")) or clean_host(e.get("host"))
            found[key] = {"host": clean_host(e.get("host")), "name": str(e.get("name") or "PlayStation")[:60],
                          "target": e["target"], "state": "standby" if e.get("state") == "standby" else "ready"}
        with self.lock:
            if not host:
                self.found = {}
            self.found.update(found)
            changed = False
            for key, f in found.items():
                c = self.data["consoles"].get(key)
                if c and c.get("host") != f["host"]:
                    c["host"] = f["host"]  # the console got another address
                    changed = True
            if changed:
                self._save()
        self.changed()
        if not found:
            return {"ok": False, "text": "No console answered. Is it on, or in rest mode with Remote Play allowed, "
                                         "on this network? Or type its address."}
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
                         secret={"pin": pin, "account_id": account}, timeout=40)
        except HelperError as e:
            return {"ok": False, "text": f"{f['name']} was not linked: {e.text}"}
        finally:
            self._done()
        got = next((e for e in events if e.get("event") == "registered"), None)
        needed = ("regist_key", "rp_key", "rp_key_type", "server_mac")
        if not got or any(got.get(k) in (None, "") for k in needed):
            return {"ok": False, "text": f"{f['name']} sent no keys. Try linking again."}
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
        return c, f.get("host") or c["host"], f.get("name") or c.get("nickname") or "the console"

    def wake(self, key: str) -> dict:
        try:
            c, host, name = self._linked(key)
            self._start("waking " + name)
        except HelperError as e:
            return {"ok": False, "text": e.text}
        try:
            run(self._helper(), ["wake", "--host", host, "--target", c["target"]],
                secret={"regist_key": c["regist_key"]}, timeout=15)
        except HelperError as e:
            return {"ok": False, "text": f"{name} did not wake: {e.text}"}
        finally:
            self._done()
        self._news(f"{name} is waking up.", "info")
        return {"ok": True, "text": f"{name} is waking up: it takes up to half a minute."}

    def forget(self, key: str) -> dict:
        with self.lock:
            if self.playing == key and self.session:
                return {"ok": False, "text": "Stop playing on it first."}
            gone = self.data["consoles"].pop(key, None)
            if gone:
                self._save()
        self.changed()
        return {"ok": bool(gone), "text": "Forgotten on this computer. Link it again to play on it." if gone else "Not linked."}

    # -------------------------------------------------------------- playing

    def play(self, key: str, dualsense: bool = False, wait_for_wake: float = 40.0) -> dict:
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
            self.stopping = False
            asleep = self.found.get(key, {}).get("state") == "standby"
        self._news(f"Waking {name}…" if asleep else f"Connecting to {name}…", status="waking" if asleep else "connecting")
        threading.Thread(target=self._play, args=(command, key, c, host, name, asleep, dualsense, wait_for_wake),
                         name="console-play", daemon=True).start()
        return {"ok": True, "text": ""}

    def _play(self, command, key, c, host, name, asleep, dualsense, wait_for_wake) -> None:
        try:
            if asleep:
                run(command, ["wake", "--host", host, "--target", c["target"]], secret={"regist_key": c["regist_key"]},
                    timeout=15)
                until = time.monotonic() + wait_for_wake
                while True:
                    if self.status != "waking":
                        return  # stopped meanwhile
                    seen = run(command, ["discover", "--host", host, "--timeout-ms", "1500"], timeout=10)
                    if any(e.get("event") == "console" and e.get("state") == "ready" for e in seen):
                        break
                    if time.monotonic() > until:
                        raise HelperError("asleep", f"{name} did not wake up. Is Remote Play allowed in rest mode?")
                    time.sleep(1.0)
                with self.lock:
                    if key in self.found:
                        self.found[key]["state"] = "ready"
                self._news(f"Connecting to {name}…", status="connecting")
            keys = {k: c[k] for k in ("regist_key", "rp_key", "rp_key_type", "server_mac")}
            with self.lock:
                if self.status != "connecting":
                    return
                self.session = PlaySession(command, host, c["target"], keys, dualsense,
                                           lambda event: self._event(key, name, event))
        except HelperError as e:
            with self.lock:
                self.playing = ""
                if self.status == "idle":
                    return  # stopped meanwhile
                self.ended = e.text
            self._news(e.text, "error", status="idle")

    def _event(self, key: str, name: str, event: dict) -> None:
        kind = event.get("event")
        if kind == "connecting":
            self._news(f"Connecting to {name}…", status="connecting")
        elif kind == "connected":
            self._news(f"Playing on {name}: your controller goes to the console, OBS keeps showing it.", "success",
                       status="playing")
        elif kind == "rumble":
            self.rumble(_byte(event.get("left")), _byte(event.get("right")))
        elif kind == "error":
            self._news(f"Remote Play: {event.get('message') or event.get('code') or 'it stopped'}", "error")
        elif kind == "quit":
            text = event.get("text") or event.get("reason") or ""
            self._news(f"{name} ended the connection" + (f": {text}" if text else "."), "warn")
        elif kind == "ended":
            self.rumble(0, 0)
            with self.lock:
                was, by_you = self.status, self.stopping
                self.session = None
                self.playing = ""
                self.status = "idle"
                self.stopping = False
            told = self.text.startswith((f"{name} ended", "Remote Play:"))
            failed = event.get("exit") not in (0, None)
            if by_you:
                text, level = f"Stopped playing on {name}.", "info"
            elif told:
                text, level = self.text, ""
            elif was == "connecting":
                text, level = f"{name} could not be reached for playing.", "error"
            elif failed:
                text, level = f"The connection to {name} broke off.", "warn"
            else:
                text, level = f"{name} ended the connection.", "warn"
            with self.lock:
                self.ended = "" if by_you else text
            if level:
                self._news(text, level)
            else:
                self.changed()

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


def _byte(v) -> int:
    try:
        return max(0, min(255, int(v)))
    except (TypeError, ValueError):
        return 0
