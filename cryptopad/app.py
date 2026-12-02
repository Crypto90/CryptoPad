"""Starting CryptoPad: settings, skins, the input process, the server and the window."""

from __future__ import annotations

import argparse
import json
import logging
import multiprocessing
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

from . import VERSION, gamepad, updater as updates
from .console import Consoles
from .server import Core, create_app
from .settings import Settings
from .skins import Skins


def lan_ip() -> str:
    """This computer's address on the local network (no packet is sent), or 127.0.0.1."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def running_instance(port: int) -> bool:
    """Whether CryptoPad already answers on this port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=0.6) as r:
            return json.loads(r.read(4096)).get("app") == "CryptoPad"
    except (OSError, ValueError):
        return False


def free_port(preferred: int, attempts: int = 20) -> int:
    for port in range(preferred, preferred + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    return preferred


def start_input(core: Core):
    ctx = multiprocessing.get_context("spawn")
    out_q, cmd_q, stop = ctx.Queue(), ctx.Queue(), ctx.Event()
    process = ctx.Process(target=gamepad.run, args=(out_q, cmd_q, stop), name="cryptopad-input", daemon=True)
    process.start()
    core.commands = cmd_q
    cmd_q.put({"maps": core.pad_maps()})  # your own buttons (Map buttons), per controller

    def reader():
        while not core.quit.is_set():
            try:
                state = out_q.get(timeout=0.5)
            except Exception:  # noqa: BLE001 - queue.Empty, or the process is gone
                if not process.is_alive() and not core.quit.is_set():
                    core.log("The controller reader stopped; restart CryptoPad.", "error")
                    return
                continue
            if state.get("event"):
                core.take_event(state)  # the Map buttons heard a control; the raw numbers
            else:
                core.take_pad(state)

    threading.Thread(target=reader, name="input-reader", daemon=True).start()
    return process, stop


def to_input(holder: dict, command: dict) -> None:
    """A command for the input process (the console's rumble, its light bar), once it runs."""
    core = holder.get("core")
    if core is not None and core.commands is not None:
        core.commands.put(command)


def open_window(core: Core, url: str) -> bool:
    """CryptoPad's window: the panel in the system's web view. False if there is none here."""
    try:
        import webview
    except Exception:  # noqa: BLE001 - no web view on this system
        return False
    try:
        window = webview.create_window(f"CryptoPad {VERSION}", url, width=1240, height=820,
                                       min_size=(980, 660), background_color="#0b0d12")

        def closer():
            core.quit.wait()
            try:
                window.destroy()
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=closer, daemon=True).start()
        webview.start()
        return True
    except Exception as e:  # noqa: BLE001
        core.log(f"No window ({e}); the panel opens in your browser.", "warn")
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="CryptoPad", description="A live controller overlay for OBS.")
    parser.add_argument("--port", type=int, help="the port to use (default: the saved one, 5001)")
    parser.add_argument("--browser", action="store_true", help="open the panel in the browser instead of a window")
    parser.add_argument("--no-window", action="store_true", help="open nothing; serve the overlay and the panel only")
    parser.add_argument("--no-input", action="store_true", help="read no controller (for tests)")
    parser.add_argument("--after-update", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    settings = Settings()
    preferred = args.port or settings.get("port")
    if args.after_update:
        # Started by the version before, which quits now: wait until it has let the port go
        for _ in range(80):
            if not running_instance(preferred):
                break
            time.sleep(0.25)
    updates.clean_old()
    if running_instance(preferred):
        webbrowser.open(f"http://127.0.0.1:{preferred}/app")
        return 0
    port = free_port(preferred)

    holder = {}
    skins = Skins(settings, log=lambda text, level="info": holder["core"].log(text, level) if "core" in holder else None)
    updater = updates.Updater(settings, log=lambda text, level="info": holder["core"].log(text, level) if "core" in holder else None)
    consoles = Consoles(
        log=lambda text, level="info": holder["core"].log(text, level) if "core" in holder else None,
        changed=lambda: holder["core"].hub.publish("state", {}) if "core" in holder else None,
        rumble=lambda left, right, hold=True: to_input(holder, {"rumble": [left, right], "hold": hold}),
        led=lambda r, g, b: to_input(holder, {"led": [r, g, b]}))
    core = Core(settings, skins, port, lan_ip(), updater, consoles)
    holder["core"] = core
    core.log(f"CryptoPad {VERSION} started." + (" Updated." if args.after_update else ""), "success" if args.after_update else "info")
    if port != preferred:
        core.log(f"Port {preferred} is taken: CryptoPad uses {port} this time.", "warn")
    if settings.get("migrated_from"):
        core.log("Took over your controller from CryptoPad 0.2.", "info")

    from werkzeug.serving import make_server
    server = make_server("0.0.0.0", port, create_app(core), threaded=True)
    threading.Thread(target=server.serve_forever, name="http", daemon=True).start()
    core.log(f"Overlay for OBS: http://127.0.0.1:{port}/", "success")

    threading.Thread(target=core.demo_loop, name="demo", daemon=True).start()
    process = stop = None
    if not args.no_input:
        process, stop = start_input(core)

    skins.refresh()

    updater.check_if_due()

    def every_while():
        while not core.quit.wait(1800):
            skins.refresh_if_due()
            updater.check_if_due()

    threading.Thread(target=every_while, name="skins-timer", daemon=True).start()

    url = f"http://127.0.0.1:{port}/app"
    shown = False
    if not args.no_window and not args.browser:
        shown = open_window(core, url)
        core.quit.set()
    if not shown:
        if not args.no_window:
            webbrowser.open(url)
        print(f"CryptoPad {VERSION}: panel {url}, overlay http://127.0.0.1:{port}/ (Ctrl+C to quit)", flush=True)
        try:
            while not core.quit.wait(0.5):
                pass
        except KeyboardInterrupt:
            pass
    core.quit.set()
    consoles.stop()  # the console's connection ends with CryptoPad
    consoles.pair_cancel()
    if stop is not None:
        stop.set()
        process.join(timeout=1.5)
        if process.is_alive():
            process.terminate()
    server.shutdown()
    os._exit(0)  # noqa: SLF001 - the web server's threads must not hold the exit
