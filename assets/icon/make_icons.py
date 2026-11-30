"""Makes CryptoPad's app icons from icon.svg and icon-small.svg.

    python3 assets/icon/make_icons.py

Renders the SVGs with a headless Google Chrome (its own temporary profile), then writes
- icon.ico (16, 20, 24, 32, 40, 48, 64, 128, 256 px) for Windows and the Linux build,
- icon.icns for macOS (iconutil; the tile on Apple's grid: 824 of 1024 px with room around it),
- cryptopad/web/img/icon.svg and icon-512.png for the panel.
Needs Pillow; icon.icns needs macOS.
"""

import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def render(svg_path: str, size: int, out: str, profile: str, inset: int = 0) -> None:
    """One PNG of an SVG at `size` pixels, transparent around it, the tile `inset` pixels in."""
    with open(svg_path, encoding="utf-8") as f:
        svg = f.read()
    inner = size - 2 * inset
    html = os.path.join(profile, "page.html")
    sized = svg.replace("<svg ", '<svg width="%d" height="%d" ' % (inner, inner), 1)
    with open(html, "w", encoding="utf-8") as f:
        f.write('<html><body style="margin:0;background:transparent">'
                '<div style="position:absolute;left:%dpx;top:%dpx;width:%dpx;height:%dpx">%s</div></body></html>'
                % (inset, inset, inner, inner, sized))
    subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    f"--user-data-dir={profile}/chrome", "--default-background-color=00000000",
                    f"--window-size={size},{size}", f"--screenshot={out}", "file://" + html],
                   check=True, capture_output=True)
    im = Image.open(out).convert("RGBA")
    if im.size != (size, size):
        im = im.crop((0, 0, size, size))
    im.save(out)


def main() -> int:
    big, small = os.path.join(HERE, "icon.svg"), os.path.join(HERE, "icon-small.svg")
    work = tempfile.mkdtemp(prefix="cryptopad-icons-")
    try:
        pngs = {}
        for size in (16, 20, 24, 32, 40, 48, 64, 128, 256, 512, 1024):
            out = os.path.join(work, f"{size}.png")
            render(small if size <= 32 else big, size, out, work)
            pngs[size] = out
        ico_sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
        images = [Image.open(pngs[s]) for s in ico_sizes]
        images[-1].save(os.path.join(ROOT, "icon.ico"), format="ICO", sizes=[(s, s) for s in ico_sizes],
                        append_images=images[:-1])
        Image.open(pngs[512]).save(os.path.join(ROOT, "cryptopad", "web", "img", "icon-512.png"))
        shutil.copy(big, os.path.join(ROOT, "cryptopad", "web", "img", "icon.svg"))
        if sys.platform == "darwin":
            iconset = os.path.join(work, "CryptoPad.iconset")
            os.makedirs(iconset)
            for base in (16, 32, 128, 256, 512):
                for scale in (1, 2):
                    px = base * scale
                    out = os.path.join(iconset, f"icon_{base}x{base}{'@2x' if scale == 2 else ''}.png")
                    # Apple's grid: the tile is 824 of 1024, centred, with room for its shadow
                    render(small if px <= 32 else big, px, out, work, inset=round(px * 100 / 1024))
            subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(ROOT, "icon.icns")], check=True)
        print("icon.ico, icon.icns, cryptopad/web/img/icon.svg, icon-512.png written")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
