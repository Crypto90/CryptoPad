"""Where CryptoPad keeps its files, on Windows, macOS and Linux."""

from __future__ import annotations

import os
import sys

APP_DIR_NAME = "CryptoPad"


def resource_dir() -> str:
    """The folder with the ``web/`` files: inside the bundle when frozen, next to this file otherwise."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "cryptopad")
    return os.path.dirname(os.path.abspath(__file__))


def web_dir() -> str:
    return os.path.join(resource_dir(), "web")


def program_dir() -> str:
    """The folder of the executable (frozen) or of CryptoPad.py: where 0.2.x kept its settings."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir() -> str:
    """A writable folder of the user's own for settings and skins (made if missing).

    ``CRYPTOPAD_DATA`` overrides it (portable use, tests).
    """
    override = os.environ.get("CRYPTOPAD_DATA")
    if override:
        path = override
    elif sys.platform == "win32":
        path = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_DIR_NAME)
    elif sys.platform == "darwin":
        path = os.path.join(os.path.expanduser("~/Library/Application Support"), APP_DIR_NAME)
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        path = os.path.join(base, APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def legacy_settings_files() -> list:
    """Where CryptoPad 0.2.x may have left its settings, newest place first."""
    out = [os.path.join(program_dir(), "cryptopad_settings.json")]
    if sys.platform == "win32":
        out.append(os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                                "Crypto90s_CryptoPad", "cryptopad_settings.json"))
    return out
