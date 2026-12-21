"""Dev tool: draw the app icon (vermilion rounded square with three sound bars) as .ico and .png.

    uv run python scripts/make_icon.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "note_explainer" / "assets"
ACCENT = (228, 87, 46, 255)


def draw(size: int) -> Image.Image:
    scale = 4  # supersample for smooth edges
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = s / 64
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=18 * u, fill=ACCENT)
    for x, y, h in ((17, 24, 16), (29, 16, 32), (41, 21, 22)):
        d.rounded_rectangle((x * u, y * u, (x + 6) * u, (y + h) * u), radius=3 * u, fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    big = draw(256)
    big.save(OUT / "icon.png")
    big.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("saved", OUT / "icon.ico")


if __name__ == "__main__":
    main()
