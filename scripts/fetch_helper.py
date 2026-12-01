#!/usr/bin/env python3
"""Puts controltogether-pad, the Remote Play program, into a CryptoPad build (cryptopad/helper/).

It comes from the ControlTogether release named in cryptopad/helper/release.json: its zip for this
system, checked against the SHA-256 written there, and unpacked into cryptopad/helper/<system>/.
CryptoPad's builds carry it beside CryptoPad, as a separate program (AGPL-3.0); CryptoPad starts it
and talks to it over its input and output (cryptopad/console.py).

    python scripts/fetch_helper.py            # nothing named in release.json: says so, builds go on
    python scripts/fetch_helper.py --require  # a release build: a named, checked program or a failure
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import stat
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELPER_DIR = os.path.join(ROOT, "cryptopad", "helper")


def system() -> str:
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read(200 * 1024 * 1024)


def unpack(data: bytes, into: str) -> list:
    """Unpacks the zip, refusing anything outside `into` or not a plain file or folder; keeps x bits."""
    out = []
    root = os.path.realpath(into)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            name = info.filename
            mode = info.external_attr >> 16
            if name.startswith(("/", "\\")) or ":" in name or ".." in name.replace("\\", "/").split("/"):
                raise SystemExit(f"refused: {name!r} points outside the folder")
            if stat.S_ISLNK(mode):
                raise SystemExit(f"refused: {name!r} is a link")
            target = os.path.realpath(os.path.join(into, name))
            if os.path.commonpath([root, target]) != root:
                raise SystemExit(f"refused: {name!r} points outside the folder")
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
            if mode & 0o111 and sys.platform != "win32":
                os.chmod(target, 0o755)
            out.append(target)
    return out


def fetch(release: dict, platform: str, into: str, require: bool, get=download) -> str:
    """The program for `platform`, unpacked into `into`; "" when release.json names none (and not required)."""
    tag = release.get("tag") or ""
    asset = (release.get("assets") or {}).get(platform) or {}
    if not tag or not asset.get("name"):
        if require:
            raise SystemExit("cryptopad/helper/release.json names no ControlTogether release with controltogether-pad "
                             f"for {platform}: a release build needs one.")
        print(f"No controltogether-pad named for {platform}: this build has no Remote Play.")
        return ""
    want = (asset.get("sha256") or "").lower()
    if len(want) != 64:
        raise SystemExit(f"release.json has no SHA-256 for {asset['name']}: it is not fetched unchecked.")
    url = f"https://github.com/{release.get('repo') or 'Crypto90/ControlTogether'}/releases/download/{tag}/{asset['name']}"
    data = get(url)
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        raise SystemExit(f"{asset['name']} has the SHA-256 {got}, not {want}: refused.")
    folder = os.path.join(into, platform)
    files = unpack(data, folder)
    name = "controltogether-pad" + (".exe" if platform == "windows" else "")
    exe = next((f for f in files if os.path.basename(f) == name), "")
    if not exe:
        raise SystemExit(f"{asset['name']} holds no {name}.")
    if platform != "windows":
        os.chmod(exe, 0o755)
    print(f"controltogether-pad {tag} for {platform}: {exe} ({len(files)} files, SHA-256 checked)")
    return exe


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--require", action="store_true", help="fail when release.json names no program")
    ap.add_argument("--platform", default=system(), choices=["windows", "macos", "linux"])
    args = ap.parse_args()
    with open(os.path.join(HELPER_DIR, "release.json"), "r", encoding="utf-8") as f:
        release = json.load(f)
    fetch(release, args.platform, HELPER_DIR, args.require)
    return 0


if __name__ == "__main__":
    sys.exit(main())
