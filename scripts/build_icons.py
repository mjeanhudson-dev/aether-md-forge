#!/usr/bin/env python3
# ==============================================================================
# LABEL:               Build Aether MD Forge icons
# USE:                 Regenerate ui/assets/aether-forge-icon.png and .ico from the logo geometry.
# MECHANISM_OF_ACTION: Draws the prism badge at 1024px with Pillow, downsamples with LANCZOS, writes a
#                      256px PNG and a multi-size ICO (16-256). Pure local, no network.
# ==============================================================================
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "ui" / "assets"
K = 4  # 256 -> 1024


def pts(*p):
    return [(x * K, y * K) for x, y in p]


def master() -> Image.Image:
    img = Image.new("RGBA", (256 * K, 256 * K), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([8 * K, 8 * K, 248 * K, 248 * K], radius=56 * K, fill=(16, 20, 29, 255),
                        outline=(255, 255, 255, 30), width=K)
    d.polygon(pts((128, 48), (60, 190), (128, 150)), fill=(10, 132, 255, 255))
    d.polygon(pts((128, 48), (196, 190), (128, 150)), fill=(90, 200, 250, 255))
    d.polygon(pts((60, 190), (196, 190), (128, 150)), fill=(160, 100, 245, 255))
    d.polygon(pts((128, 48), (150, 98), (128, 150), (106, 98)), fill=(255, 255, 255, 46))
    return img


def main() -> None:
    m = master()
    png = m.resize((256, 256), Image.LANCZOS)
    png.save(OUT / "aether-forge-icon.png")
    png.save(OUT / "aether-forge-icon.ico", sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])
    print("wrote", OUT / "aether-forge-icon.png", OUT / "aether-forge-icon.ico")


if __name__ == "__main__":
    main()
