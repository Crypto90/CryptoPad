# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: one CryptoPad.exe on Windows, CryptoPad.app on macOS, one CryptoPad-Linux file on Linux.
#   pyinstaller --noconfirm CryptoPad.spec

import re
import sys

from PyInstaller.utils.hooks import collect_submodules

with open("cryptopad/__init__.py", encoding="utf-8") as f:
    VERSION = re.search(r'VERSION = "([^"]+)"', f.read()).group(1)

PUBLISHER = "GamerNova.net"  # shown as the publisher ("Herausgeber") by Windows, as ControlTogether's
COPYRIGHT = "GNU AGPL 3.0. (c) 2025-2026 Crypto90, GamerNova.net"

hidden = ["cryptography.hazmat.primitives.asymmetric.ed25519", "pygame._sdl2.controller"]
hidden += collect_submodules("webview.platforms") if sys.platform != "linux" else []

a = Analysis(
    ["CryptoPad.py"],
    pathex=[],
    binaries=[],
    # cryptopad/helper: controltogether-pad (scripts/fetch_helper.py), a separate AGPL program CryptoPad starts
    # cryptopad/data: the community's controller list (SDL_GameControllerDB, zlib licence), read by SDL
    datas=[("cryptopad/web", "cryptopad/web"), ("cryptopad/helper", "cryptopad/helper"), ("cryptopad/data", "cryptopad/data")],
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
        icon="icon.icns",
        target_arch=None,
        codesign_identity=None,
    )
    coll = COLLECT(exe, a.binaries, a.datas, name="CryptoPad")
    app = BUNDLE(
        coll,
        name="CryptoPad.app",
        icon="icon.icns",
        bundle_identifier="com.crypto90.cryptopad",
        version=VERSION,
        info_plist={
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            # Play on the console (macOS 15+): asked once, for controltogether-pad, which CryptoPad starts
            "NSLocalNetworkUsageDescription": "CryptoPad finds your PS5, PS4 or ControlTogether game computer on "
                                              "your network and sends your controller to it when you play there.",
            "NSHumanReadableCopyright": COPYRIGHT,
        },
    )
else:
    version_info = None
    if sys.platform == "win32":
        from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                          VarFileInfo, VarStruct, VSVersionInfo)
        numbers = tuple(int(x) for x in VERSION.split(".")) + (0,)
        version_info = VSVersionInfo(
            ffi=FixedFileInfo(filevers=numbers, prodvers=numbers, mask=0x3F, flags=0x0, OS=0x40004,
                              fileType=0x1, subtype=0x0, date=(0, 0)),
            kids=[
                StringFileInfo([StringTable("040904B0", [
                    StringStruct("CompanyName", PUBLISHER),
                    StringStruct("FileDescription", "CryptoPad"),
                    StringStruct("FileVersion", VERSION),
                    StringStruct("InternalName", "CryptoPad"),
                    StringStruct("LegalCopyright", COPYRIGHT),
                    StringStruct("OriginalFilename", "CryptoPad.exe"),
                    StringStruct("ProductName", "CryptoPad"),
                    StringStruct("ProductVersion", VERSION),
                    StringStruct("Comments", "Your controller live in OBS, with free colours and ControlTogether's skins"),
                ])]),
                VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
            ],
        )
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
        version=version_info,
    )
