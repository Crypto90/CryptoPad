"""The local web server: the overlay for OBS, the control panel, and their live updates.

- ``/`` is the overlay for an OBS browser source: transparent, the controller fitted into the source.
  Reachable from the local network too, for a second streaming computer.
- ``/app`` is the control panel (shown in CryptoPad's window). It and everything that changes
  something answer only on this computer, only to a page that carries this run's token, and only
  under the names 127.0.0.1 or localhost (no other web page or address can drive it).
- ``/events`` streams the controller's state (server-sent events) to both.

The overlay also plays the button sounds (``web/js/presssounds.js``, recordings in ``web/sounds/presses/``):
the stream hears the presses. The panel stays silent: the controller in your hands already clicks, a copy
would come late, and OBS's desktop audio would put it into the stream a second time.
"""

from __future__ import annotations

import datetime
import json
import os
import queue
import re
import secrets
import threading
import time
from functools import wraps

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from . import VERSION, keys, paths, skinfile
from .gamepad import IDLE, clean_map, demo_state
from .settings import (DRAWN_FROM, SHAPE_COLOURS, SHAPES, clean_colours, clean_look, clean_pad_maps, clean_volume,
                       colour_for, colour_name, shape_of_colour)

LOCAL_ADDRESSES = ("127.0.0.1", "::1", "::ffff:127.0.0.1")


class Hub:
    """Server-sent events to every open overlay and panel."""

    def __init__(self):
        self.lock = threading.Lock()
        self.subscribers = []

    def subscribe(self):
        q = queue.Queue(maxsize=256)
        with self.lock:
            self.subscribers.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subscribers:
                self.subscribers.remove(q)

    def publish(self, event: str, data) -> None:
        text = f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"
        with self.lock:
            for q in list(self.subscribers):
                try:
                    q.put_nowait(text)
                except queue.Full:
                    pass


class Core:
    """What the server, the window and the input process share."""

    def __init__(self, settings, skins, port: int, lan_ip: str, updater=None, consoles=None):
        self.settings = settings
        self.skins = skins
        self.updater = updater
        self.consoles = consoles  # console.Consoles: playing on a PS5 or PS4 over Remote Play
        self.port = port
        self.lan_ip = lan_ip
        self.token = secrets.token_urlsafe(24)
        self.hub = Hub()
        self.pad = dict(IDLE, devices=[], device=None)
        self.demo = False
        self.error = ""
        self.log_lines = []
        self.log_lock = threading.Lock()
        self.commands = None  # the input process's command queue
        self.quit = threading.Event()
        skins.on_change(lambda: self.hub.publish("state", {}))
        if updater is not None:
            updater.on_change(lambda: self.hub.publish("state", {}))

    def log(self, text: str, level: str = "info") -> None:
        line = {"time": datetime.datetime.now().strftime("%H:%M:%S"), "text": text, "level": level}
        with self.log_lock:
            self.log_lines = (self.log_lines + [line])[-200:]
        self.hub.publish("log", line)

    def take_pad(self, state: dict) -> None:
        before = self.pad
        if state.get("error"):
            self.error = state["error"]
            self.log(self.error, "error")
        self.pad = state
        if self.consoles is not None:
            self.consoles.feed(state)  # the controller you hold, never the demo
        was = {d["id"]: d for d in before.get("devices") or []}
        now = {d["id"]: d for d in state.get("devices") or []}
        for i, d in now.items():
            if i not in was:
                self.log_connected(d)
        for i, d in was.items():
            if i not in now:
                self.log(f"Controller disconnected: {d['name']}", "warn")
        if was != now or any(before.get(k) != state.get(k) for k in ("connected", "device", "chosen")):
            self.hub.publish("state", {})  # the panel's controller card: another one in use, a new map
        if not self.demo:
            self.hub.publish("pad", self.shown_pad())

    def log_connected(self, d: dict) -> None:
        if d.get("how") == "guess":
            self.log(f"Controller connected: {d['name']}. CryptoPad doesn't know its layout and guesses its "
                     "buttons: if they don't match, map them under Setup.", "warn")
        elif d.get("how") == "own":
            self.log(f"Controller connected: {d['name']}, with your own buttons", "success")
        else:
            self.log(f"Controller connected: {d['name']}", "success")

    def take_event(self, event: dict) -> None:
        """From the input process: the control the Map buttons asked for, heard; the raw numbers."""
        if event.get("event") in ("captured", "raw", "mapping"):
            self.hub.publish(event["event"], {k: v for k, v in event.items() if k != "event"})

    def pad_maps(self) -> dict:
        """Your own buttons for the input process: {guid: {control: binding}}."""
        return {guid: entry["map"] for guid, entry in self.settings.get("pad_maps").items()}

    def shown_pad(self) -> dict:
        if self.demo:
            return demo_state(time.monotonic())
        p = self.pad
        return {k: p.get(k, IDLE[k]) for k in IDLE}

    def demo_loop(self) -> None:
        while not self.quit.is_set():
            if self.demo:
                self.hub.publish("pad", self.shown_pad())
                time.sleep(1 / 60)
            else:
                time.sleep(0.2)

    # -------------------------------------------------------------- the look drawn

    def drawing(self, shape: str, look: str, any_skin: bool = False) -> dict:
        """What to draw for a shape (ds, ds4, xb) and a look: a free colour, or a skin's pictures.

        `look` is "colours" (your free colours), "skin:<id>", or for one overlay source
        "colour:<folder>" (a colour of any controller). A skin is drawn only when it is yours
        (or for the panel's preview); otherwise your free colours.
        """
        shape = shape if shape in ("ds", "ds4", "xb") else "ds"
        if look.startswith("skin:"):
            sid = look[5:]
            skin = self.skins.skin(sid)
            if skin and (any_skin or self.skins.owned(sid)):
                sh = skin["shapes"][shape]
                return {"kind": "skin", "shape": shape, "id": sid, "name": skin["name"],
                        "version": skin["version"], "vb": sh["vb"], "travel": sh["travel"],
                        "press": skin["press"], "names": skinfile.sprite_names(skin, shape),
                        "owned": self.skins.owned(sid)}
        colours = self.settings.get("colours")
        if look.startswith("colour:"):
            folder = look[7:]
            of = shape_of_colour(folder)
            if of == "ds":
                colours = {"ds": folder, "ds4": "", "xb": ""}
            elif of:
                colours = {**colours, of: folder}
        folder, follows = colour_for(shape, colours)
        return {"kind": "colour", "shape": shape, "folder": folder, "name": colour_name(folder),
                "follows": follows, "owned": True}

    def sound(self) -> dict:
        """The button sounds as the overlay plays them: on, and how loud (0..100)."""
        return {"on": bool(self.settings.get("press_sounds")), "volume": self.settings.get("press_volume")}

    def urls(self) -> dict:
        local = f"http://127.0.0.1:{self.port}/"
        out = {"local": local, "app": f"http://127.0.0.1:{self.port}/app"}
        if self.lan_ip and self.lan_ip != "127.0.0.1":
            out["lan"] = f"http://{self.lan_ip}:{self.port}/"
        return out

    def state(self) -> dict:
        s = self.settings
        return {
            "version": VERSION,
            "urls": self.urls(),
            "shape": s.get("shape"),
            "look": s.get("look"),
            "hideIdle": bool(s.get("hide_idle")),
            "sound": self.sound(),
            "demo": self.demo,
            "pad": {k: self.pad.get(k) for k in ("connected", "name", "kind", "device", "chosen", "devices")},
            "error": self.error,
            "colours": clean_colours(s.get("colours")),
            "colourNow": {shape: dict(zip(("folder", "follows"), colour_for(shape, s.get("colours"))))
                          for shape in ("ds", "ds4", "xb")},
            "palette": {shape: [{"folder": f, "name": colour_name(f)} for f in folders]
                        for shape, folders in SHAPE_COLOURS.items()},
            "links": {"shop": keys.KOFI_SHOP, "support": keys.KOFI_SUPPORT, "anyFour": keys.KOFI_ANY_FOUR,
                      "controltogether": keys.CONTROLTOGETHER_URL, "cryptopad": keys.CRYPTOPAD_URL},
            "migratedFrom": s.get("migrated_from"),
            "seenSkins": s.get("seen_skins"),
            "update": self.updater.state() if self.updater else None,
            "console": self.consoles.state() if self.consoles else None,
            **self.skins.state(),
        }


def create_app(core: Core) -> Flask:
    web = paths.web_dir()
    app = Flask(__name__, static_folder=None)
    app.config["JSON_SORT_KEYS"] = False

    def local_only(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            host = (request.host or "").rsplit(":", 1)[0].strip("[]")
            if request.remote_addr not in LOCAL_ADDRESSES or host not in ("127.0.0.1", "localhost", "::1"):
                abort(403)
            if request.method == "POST" and request.headers.get("X-CryptoPad") != core.token:
                abort(403)
            return view(*args, **kwargs)
        return wrapped

    @app.after_request
    def headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # -------------------------------------------------------------- pages and files

    @app.get("/")
    def overlay():
        return send_from_directory(web, "overlay.html", max_age=0)

    @app.get("/app")
    @local_only
    def panel():
        with open(os.path.join(web, "app.html"), "r", encoding="utf-8") as f:
            page = f.read().replace("__TOKEN__", core.token)
        return Response(page, mimetype="text/html", headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                       "script-src 'self'; connect-src 'self'; frame-ancestors 'none'"})

    @app.get("/assets/<path:name>")
    def assets(name):
        return send_from_directory(web, name, max_age=0)

    @app.get("/pad/<path:name>")
    def pad_pictures(name):
        pads = os.path.join(web, "pad")
        # A colour drawn from another one's pictures brings only those it changes (base.svg and so on)
        folder, _, file = name.partition("/")
        drawn_from = DRAWN_FROM.get(folder)
        if drawn_from and file and not os.path.isfile(os.path.join(pads, folder, file)):
            return send_from_directory(os.path.join(pads, drawn_from), file, max_age=86400)
        return send_from_directory(pads, name, max_age=86400)

    @app.get("/sprite/<sid>/<int:version>/<shape>/<name>.svg")
    def sprite(sid, version, shape, name):
        skin = core.skins.skin(sid)
        if not skin or skin["version"] != version or shape not in skinfile.SHAPES:
            abort(404)
        svg = skinfile.rest_svg(skin, shape) if name == "rest" else skinfile.sprite_svg(skin, shape, name)
        if not svg:
            abort(404)
        return Response(svg, mimetype="image/svg+xml", headers={
            "Cache-Control": "public, max-age=86400", "Content-Security-Policy": "default-src 'none'"})

    # -------------------------------------------------------------- the overlay's questions

    @app.get("/api/drawing")
    def drawing():
        shape = request.args.get("shape", "ds")
        look = request.args.get("look") or core.settings.get("look")
        if not (look.startswith("colour:") and shape_of_colour(look[7:])):
            look = clean_look(look)
        any_skin = request.args.get("try") == core.token
        return jsonify(core.drawing(shape, look, any_skin))

    @app.get("/api/overlay")
    def overlay_settings():
        return jsonify({"shape": core.settings.get("shape"), "look": core.settings.get("look"),
                        "hideIdle": bool(core.settings.get("hide_idle")), "sound": core.sound(),
                        "pad": core.shown_pad()})

    @app.get("/events")
    def events():
        q = core.hub.subscribe()

        def stream():
            try:
                yield "retry: 1500\n\n"
                yield f"event: hello\ndata: {json.dumps({'version': VERSION})}\n\n"
                yield f"event: pad\ndata: {json.dumps(core.shown_pad())}\n\n"
                while not core.quit.is_set():
                    try:
                        yield q.get(timeout=15)
                    except queue.Empty:
                        yield ": still here\n\n"
            finally:
                core.hub.unsubscribe(q)

        return Response(stream(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    # -------------------------------------------------------------- the panel

    @app.get("/api/state")
    @local_only
    def state():
        return jsonify(core.state())

    @app.get("/api/log")
    @local_only
    def log():
        with core.log_lock:
            return jsonify(core.log_lines)

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @app.post("/api/settings")
    @local_only
    def change_settings():
        data = body()
        changes = {}
        if data.get("shape") in SHAPES:
            changes["shape"] = data["shape"]
        if isinstance(data.get("look"), str):
            look = clean_look(data["look"])
            if look.startswith("skin:") and not core.skins.owned(look[5:]):
                return jsonify({"ok": False, "text": "This skin is not yours yet."}), 403
            changes["look"] = look
        pick = data.get("colour")
        if isinstance(pick, dict) and pick.get("shape") in SHAPE_COLOURS:
            folder = pick.get("folder")
            if folder in SHAPE_COLOURS[pick["shape"]] or (folder == "" and pick["shape"] != "ds"):
                changes["colours"] = {**core.settings.get("colours"), pick["shape"]: folder}
                changes["look"] = "colours"
        if isinstance(data.get("hideIdle"), bool):
            changes["hide_idle"] = data["hideIdle"]
        # The new skin of the week was shown in the panel: once per skin (the last hundred are kept)
        seen = data.get("seenSkin")
        if isinstance(seen, str) and 0 < len(seen) <= 64 and seen not in core.settings.get("seen_skins"):
            changes["seen_skins"] = (core.settings.get("seen_skins") + [seen])[-100:]
        if changes:
            core.settings.update(**changes)
            core.hub.publish("look", {})
            core.hub.publish("state", {})
        # The button sounds: the overlay hears them at once, without drawing the controller anew
        sound = {}
        if isinstance(data.get("pressSounds"), bool):
            sound["press_sounds"] = data["pressSounds"]
        if "pressVolume" in data and clean_volume(data["pressVolume"], -1) >= 0:
            sound["press_volume"] = clean_volume(data["pressVolume"])
        if sound:
            core.settings.update(**sound)
            core.hub.publish("sound", core.sound())
            core.hub.publish("state", {})
        if isinstance(data.get("demo"), bool) and data["demo"] != core.demo:
            core.demo = data["demo"]
            core.log("Demo on: the controller plays by itself." if core.demo else "Demo off.", "info")
            core.hub.publish("state", {})
            if not core.demo:
                core.hub.publish("pad", core.shown_pad())
        device = data.get("device", False)
        if (device is None or (isinstance(device, int) and not isinstance(device, bool))) and core.commands is not None:
            core.commands.put({"choose": device})  # None: the controller in use
        return jsonify({"ok": True})

    # -------------------------------------------------------------- your controller: Map buttons

    def reader_running():
        if core.commands is None:
            abort(503)
        return core.commands

    @app.post("/api/pad/map")
    @local_only
    def pad_map():
        """The Map buttons, step by step: start on a controller, listen for one control, end."""
        data = body()
        commands = reader_running()
        step = data.get("step")
        if step == "start":
            device = data.get("device")
            commands.put({"map_start": device if isinstance(device, int) and not isinstance(device, bool) else None})
        elif step == "listen" and data.get("want") in ("button", "trigger", "stick"):
            commands.put({"capture": data["want"]})
        elif step == "end":
            commands.put({"map_end": True})
        else:
            return jsonify({"ok": False}), 400
        return jsonify({"ok": True})

    @app.post("/api/pad/save")
    @local_only
    def pad_save():
        """Your own buttons for a controller (by its GUID, so for each one of that model), or forgets them."""
        data = body()
        guid = data.get("guid")
        if not (isinstance(guid, str) and re.fullmatch(r"[0-9a-f]{32}", guid)):
            return jsonify({"ok": False, "text": "Which controller?"}), 400
        maps = core.settings.get("pad_maps")
        name = str(data.get("name") or "")[:80] or (maps.get(guid) or {}).get("name") or "the controller"
        maps.pop(guid, None)  # the newest last: past fifty controllers the oldest go
        if data.get("forget"):
            text = f"{name}: its standard buttons again."
        else:
            mapped = clean_map(data.get("map"))
            if not mapped:
                return jsonify({"ok": False, "text": "No button was mapped."}), 400
            maps[guid] = {"name": name, "map": mapped}
            text = f"{name}: your own buttons are saved."
        core.settings.update(pad_maps=clean_pad_maps(maps))
        if core.commands is not None:
            core.commands.put({"maps": core.pad_maps()})
        core.log(text, "success")
        core.hub.publish("state", {})
        return jsonify({"ok": True, "text": text})

    @app.post("/api/pad/raw")
    @local_only
    def pad_raw():
        """The raw numbers of the controller in use, for a few seconds (the panel asks again while it shows them)."""
        reader_running().put({"raw": bool(body().get("on"))})
        return jsonify({"ok": True})

    # -------------------------------------------------------------- playing on the console

    def consoles():
        if core.consoles is None:
            abort(404)
        return core.consoles

    def text(value) -> str:
        return value if isinstance(value, str) else ""

    @app.post("/api/console/account")
    @local_only
    def console_account():
        return jsonify(consoles().link_account(text(body().get("pasted"))))

    @app.post("/api/console/find")
    @local_only
    def console_find():
        return jsonify(consoles().discover(text(body().get("host"))))

    @app.post("/api/console/link")
    @local_only
    def console_link():
        data = body()
        return jsonify(consoles().register(text(data.get("key")), text(data.get("pin"))))

    @app.post("/api/console/wake")
    @local_only
    def console_wake():
        return jsonify(consoles().wake(text(body().get("key"))))

    @app.post("/api/console/play")
    @local_only
    def console_play():
        dualsense = core.pad.get("connected") and core.pad.get("kind") == 1  # a DualSense in your hands
        return jsonify(consoles().play(text(body().get("key")), dualsense=bool(dualsense)))

    @app.post("/api/console/stop")
    @local_only
    def console_stop():
        return jsonify(consoles().stop())

    @app.post("/api/console/pair")
    @local_only
    def console_pair():
        return jsonify(consoles().pair(text(body().get("key"))))

    @app.post("/api/console/pair-pin")
    @local_only
    def console_pair_pin():
        return jsonify(consoles().pair_pin(text(body().get("pin"))))

    @app.post("/api/console/pair-cancel")
    @local_only
    def console_pair_cancel():
        return jsonify(consoles().pair_cancel())

    @app.post("/api/console/passcode")
    @local_only
    def console_passcode():
        return jsonify(consoles().login_pin(text(body().get("pin"))))

    @app.post("/api/console/take-over")
    @local_only
    def console_take_over():
        return jsonify(consoles().take_over())

    @app.post("/api/console/rest")
    @local_only
    def console_rest():
        return jsonify(consoles().standby())

    @app.post("/api/console/forget")
    @local_only
    def console_forget():
        return jsonify(consoles().forget(text(body().get("key"))))

    @app.post("/api/refresh")
    @local_only
    def refresh():
        core.skins.refresh()
        return jsonify({"ok": True})

    def purchase(work):
        result = work(body())
        core.hub.publish("state", {})
        core.hub.publish("look", {})
        return jsonify(result)

    @app.post("/api/supporter")
    @local_only
    def set_key():
        return purchase(lambda d: core.skins.set_supporter_key(str(d.get("key", ""))))

    @app.post("/api/redeem")
    @local_only
    def redeem():
        return purchase(lambda d: core.skins.redeem(str(d.get("code", ""))))

    @app.post("/api/choose")
    @local_only
    def choose():
        return purchase(lambda d: core.skins.choose(str(d.get("code", "")), str(d.get("skin", ""))))

    @app.post("/api/release")
    @local_only
    def release():
        return purchase(lambda d: core.skins.release())

    @app.post("/api/lost")
    @local_only
    def lost():
        return purchase(lambda d: core.skins.lost(str(d.get("email", ""))))

    @app.post("/api/move")
    @local_only
    def move():
        return purchase(lambda d: core.skins.move(str(d.get("code", "")), str(d.get("email", ""))))

    @app.post("/api/move_confirm")
    @local_only
    def move_confirm():
        return purchase(lambda d: core.skins.move_confirm(str(d.get("code", "")), str(d.get("number", ""))))

    # Your Ko-fi e-mail (ControlTogether's docs/kofi-link.md): no account, a number to the address once
    @app.post("/api/kofi/link")
    @local_only
    def kofi_link():
        return purchase(lambda d: core.skins.link(str(d.get("email", ""))))

    @app.post("/api/kofi/confirm")
    @local_only
    def kofi_confirm():
        return purchase(lambda d: core.skins.link_confirm(str(d.get("number", ""))))

    @app.post("/api/kofi/use")
    @local_only
    def kofi_use():
        return purchase(lambda d: core.skins.use(str(d.get("ref", ""))))

    @app.post("/api/kofi/unlink")
    @local_only
    def kofi_unlink():
        return purchase(lambda d: core.skins.unlink())

    @app.post("/api/kofi/restart")
    @local_only
    def kofi_restart():
        core.skins.restart_link()
        return purchase(lambda d: {"ok": True})

    @app.post("/api/kofi/seen")
    @local_only
    def kofi_seen():
        core.skins.seen_purchases()
        return purchase(lambda d: {"ok": True})

    @app.post("/api/update/check")
    @local_only
    def update_check():
        if core.updater:
            core.updater.check()
        return jsonify({"ok": True})

    @app.post("/api/update/install")
    @local_only
    def update_install():
        if not core.updater:
            return jsonify({"ok": False, "text": "Updates are off in this build."})
        return jsonify(core.updater.install(core.quit.set))

    @app.post("/api/update/auto")
    @local_only
    def update_auto():
        on = body().get("on") is True
        core.settings.update(check_updates=on)
        if on and core.updater:
            core.updater.check_if_due()
        core.hub.publish("state", {})
        return jsonify({"ok": True})

    @app.post("/api/quit")
    @local_only
    def quit_app():
        core.quit.set()
        return jsonify({"ok": True})

    @app.get("/api/status")
    def status():
        return jsonify({"app": "CryptoPad", "version": VERSION, "port": core.port})

    return app
