"""The input process with real SDL: virtual joysticks SDL makes inside the test's own process (nothing the
system or Steam sees). A GameSir Tarantula 8K nobody has a layout for, beside a controller SDL knows: the
one in use is followed, its buttons are guessed, then mapped with the Map buttons and read by that map."""

import ctypes
import ctypes.util
import glob
import multiprocessing
import os
import queue
import threading
import time

import pytest

from cryptopad import gamepad
from cryptopad.gamepad import BITS

pygame = pytest.importorskip("pygame")

TARANTULA = (0x3537, 0x103C, b"GameSir Tarantula 8K", 0)  # vendor, product, name, SDL_JOYSTICK_TYPE_UNKNOWN
KNOWN = (0x045E, 0x0B12, b"Known Pad", 1)  # SDL_JOYSTICK_TYPE_GAMECONTROLLER: SDL maps it itself
SDL_HAT_LEFT = 0x08


class Desc(ctypes.Structure):
    """SDL_VirtualJoystickDesc (SDL 2.24 and newer, version 1)."""
    _fields_ = [("version", ctypes.c_uint16), ("type", ctypes.c_uint16), ("naxes", ctypes.c_uint16),
                ("nbuttons", ctypes.c_uint16), ("nhats", ctypes.c_uint16), ("vendor_id", ctypes.c_uint16),
                ("product_id", ctypes.c_uint16), ("padding", ctypes.c_uint16), ("button_mask", ctypes.c_uint32),
                ("axis_mask", ctypes.c_uint32), ("name", ctypes.c_char_p), ("userdata", ctypes.c_void_p),
                ("Update", ctypes.c_void_p), ("SetPlayerIndex", ctypes.c_void_p), ("Rumble", ctypes.c_void_p),
                ("RumbleTriggers", ctypes.c_void_p), ("SetLED", ctypes.c_void_p), ("SendEffect", ctypes.c_void_p)]


def sdl_library():
    """pygame-ce's own SDL 2 (the one CryptoPad reads controllers with), or None."""
    base = os.path.dirname(pygame.__file__)
    found = []
    for pattern in ("SDL2.dll", ".dylibs/libSDL2*.dylib", "../pygame_ce.libs/libSDL2*.so*", "libSDL2*.so*"):
        found += glob.glob(os.path.join(base, pattern))
    for path in found:
        try:
            lib = ctypes.CDLL(path)
            lib.SDL_JoystickAttachVirtualEx  # noqa: B018 - SDL 2.24 or newer
            return lib
        except (OSError, AttributeError):
            continue
    return None


def child(out_q, cmd_q, stop, press_q):
    """The input process as CryptoPad runs it, with two virtual joysticks attached when SDL starts."""
    import faulthandler
    import sys

    faulthandler.enable()  # a crash inside SDL shows where in the log

    def say(text):
        print(f"[virtual joysticks] {text}", file=sys.stderr, flush=True)

    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    import pygame as pg  # noqa: F811

    sdl = sdl_library()
    say(f"SDL {pg.get_sdl_version()} from {sdl._name}")
    sdl.SDL_JoystickAttachVirtualEx.argtypes = [ctypes.POINTER(Desc)]
    sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
    sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
    for f, t in (("SDL_JoystickSetVirtualButton", ctypes.c_uint8), ("SDL_JoystickSetVirtualAxis", ctypes.c_int16),
                 ("SDL_JoystickSetVirtualHat", ctypes.c_uint8)):
        getattr(sdl, f).argtypes = [ctypes.c_void_p, ctypes.c_int, t]
    handles = {}
    original = pg.joystick.init

    def init():
        original()
        if handles:  # called again (pygame's controller module starts the joysticks too)
            return
        for key, (vendor, product, name, kind) in (("known", KNOWN), ("gamesir", TARANTULA)):
            desc = Desc(version=1, type=kind, naxes=6, nbuttons=16, nhats=1, vendor_id=vendor, product_id=product, name=name)
            index = sdl.SDL_JoystickAttachVirtualEx(ctypes.byref(desc))
            handles[key] = sdl.SDL_JoystickOpen(index)
            say(f"{key} attached as {index}, open: {bool(handles[key])}")

    pg.joystick.init = init

    def driver():
        while not stop.is_set():
            try:
                who, what, n, v = press_q.get(timeout=0.1)
            except queue.Empty:
                continue
            setter = {"b": sdl.SDL_JoystickSetVirtualButton, "a": sdl.SDL_JoystickSetVirtualAxis,
                      "h": sdl.SDL_JoystickSetVirtualHat}[what]
            setter(handles[who], n, v)

    threading.Thread(target=driver, daemon=True).start()
    say("reading")
    gamepad.run(out_q, cmd_q, stop)
    say("stopped")


@pytest.mark.skipif(sdl_library() is None, reason="pygame-ce without SDL's virtual joysticks")
def test_an_unknown_controller_with_real_sdl():
    ctx = multiprocessing.get_context("spawn")
    out_q, cmd_q, stop, press_q = ctx.Queue(), ctx.Queue(), ctx.Event(), ctx.Queue()
    process = ctx.Process(target=child, args=(out_q, cmd_q, stop, press_q), daemon=True)
    process.start()
    last = {}

    def wait_for(test, what, seconds=8.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                m = out_q.get(timeout=0.2)
            except queue.Empty:
                continue
            if not m.get("event"):
                last["state"] = m
            if test(m):
                return m
        raise AssertionError(f"no {what}; last state: {last.get('state')}; input process exit code {process.exitcode}")

    def press(who, what, n, v, settle=0.15):
        press_q.put((who, what, n, v))
        time.sleep(settle)

    try:
        s = wait_for(lambda m: len(m.get("devices") or []) == 2, "two controllers", 30.0)  # a new process, SDL starting
        devices = {d["name"]: d for d in s["devices"]}
        gamesir, known = devices["GameSir Tarantula 8K"], devices["Known Pad"]
        assert gamesir["how"] == "guess" and known["how"] == "sdl", s["devices"]
        assert gamesir["counts"] == [16, 6, 1] and len(gamesir["guid"]) == 32
        # Nothing pressed yet: the one SDL knows is shown
        assert s["device"] == known["id"], s

        # A button on the GameSir: it is in use now, its buttons guessed in the Xbox order (1: the right one)
        press("gamesir", "b", 1, 1)
        s = wait_for(lambda m: m.get("device") == gamesir["id"] and m.get("buttons") == BITS["circle"], "the GameSir in use")
        press("gamesir", "b", 1, 0)

        # Map buttons: its triggers rest at one end, as on many controllers in their other mode
        press("gamesir", "a", 5, -32768)
        cmd_q.put({"map_start": None})
        wait_for(lambda m: m.get("event") == "mapping" and m.get("device") == gamesir["id"], "the mapping start")
        for want, step, release, binding in (
                ("button", ("b", 4, 1), ("b", 4, 0), "b4"),
                ("trigger", ("a", 5, 32767), ("a", 5, -32768), "a5"),
                ("stick", ("a", 1, 32767), ("a", 1, 0), "a1"),
                ("button", ("h", 0, SDL_HAT_LEFT), ("h", 0, 0), "h0.8")):
            cmd_q.put({"capture": want})
            time.sleep(0.15)  # it listens once everything is at rest
            press("gamesir", *step)
            heard = wait_for(lambda m: m.get("event") == "captured", f"the {want} heard")
            assert heard["binding"] == binding and heard["device"] == gamesir["id"]
            press("gamesir", *release)
        cmd_q.put({"map_end": True})

        # Saved: read by its own buttons from now on
        cmd_q.put({"maps": {gamesir["guid"]: {"cross": "b4", "l2": "a5", "ly": "a1", "left": "h0.8"}}})
        press("gamesir", "b", 4, 1)
        press("gamesir", "h", 0, SDL_HAT_LEFT)
        press("gamesir", "a", 5, 0)
        press("gamesir", "a", 1, 16384)
        s = wait_for(lambda m: not m.get("event") and m.get("buttons") == BITS["cross"] | BITS["left"]
                     and 120 <= m.get("l2", 0) <= 135 and 16000 <= m.get("ly", 0) <= 16500, "the GameSir by its own buttons")
        assert {d["name"]: d["how"] for d in s["devices"]}["GameSir Tarantula 8K"] == "own"

        # Chosen in the panel: the known one stays shown, whatever is pressed elsewhere
        cmd_q.put({"choose": known["id"]})
        press("gamesir", "b", 4, 0)
        press("gamesir", "b", 4, 1)
        s = wait_for(lambda m: not m.get("event") and m.get("device") == known["id"], "the chosen one")
        assert s["chosen"] == known["id"]
    finally:
        stop.set()
        process.join(5)
        if process.is_alive():
            process.terminate()
