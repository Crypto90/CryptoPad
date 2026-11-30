# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: one CryptoPad.exe on Windows, CryptoPad.app on macOS, one CryptoPad-Linux file on Linux.
#   pyinstaller --noconfirm CryptoPad.spec

import re
import sys

from PyInstaller.utils.hooks import collect_submodules

with open("cryptopad/__init__.py", encoding="utf-8") as f:
    VERSION = re.search(r'VERSION = "([^"]+)"', f.read()).group(1)

hidden = ["cryptography.hazmat.primitives.asymmetric.ed25519", "pygame._sdl2.controller"]
hidden += collect_submodules("webview.platforms") if sys.platform != "linux" else []

a = Analysis(
    ["CryptoPad.py"],
    pathex=[],
    binaries=[],
    datas=[("cryptopad/web", "cryptopad/web")],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PIL", "numpy"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    exe = EXE(
        pyz, a.scripts, [],
        exclude_binaries=True,
        name="CryptoPad",
        console=False,
        icon="icon.ico",
        target_arch=None,
        codesign_identity=None,
    )
    coll = COLLECT(exe, a.binaries, a.datas, name="CryptoPad")
    app = BUNDLE(
        coll,
        name="CryptoPad.app",
        icon="icon.ico",
        bundle_identifier="com.crypto90.cryptopad",
        version=VERSION,
        info_plist={
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            "NSHumanReadableCopyright": "CryptoPad by Crypto90 · MIT licence",
        },
    )
else:
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas, [],
        name="CryptoPad" if sys.platform == "win32" else "CryptoPad-Linux",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        runtime_tmpdir=None,
        console=False,
        disable_windowed_traceback=False,
        icon="icon.ico",
    )
