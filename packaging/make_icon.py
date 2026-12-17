"""Іконка Планувальника: static/favicon.ico (16–256 px) і static/favicon.svg.

Малюється у 1024 px і зменшується окремо під кожен розмір (LANCZOS), тому краї чисті.
Великі розміри — аркуш календаря з галочкою на фірмовому градієнті; 16–24 px — лише галочка,
бо дрібні деталі на такому розмірі зливаються.

    py -3.13 packaging/make_icon.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
C1, C2 = (124, 106, 247), (236, 72, 153)       # #7c6af7 → #ec4899 (як --accent у app.css)
INK = (76, 58, 190)                            # темніший фіолетовий для кілець і галочки
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
N = 1024


def gradient(n: int) -> Image.Image:
    """Діагональний градієнт C1 (лівий верх) → C2 (правий низ)."""
    small = Image.new("RGB", (256, 256))
    px = small.load()
    for y in range(256):
        for x in range(256):
            t = (x + y) / 510
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(C1, C2))
    return small.resize((n, n), Image.BICUBIC)


def rounded_mask(n: int, box, r: int) -> Image.Image:
    m = Image.new("L", (n, n), 0)
    ImageDraw.Draw(m).rounded_rectangle(box, radius=r, fill=255)
    return m


def tile(n: int) -> Image.Image:
    """Кругла плитка з градієнтом і м'яким відблиском згори."""
    pad = round(n * 0.035)
    box = (pad, pad, n - 1 - pad, n - 1 - pad)
    mask = rounded_mask(n, box, round(n * 0.23))
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    img.paste(gradient(n), (0, 0), mask)
    hl = Image.new("L", (n, n), 0)
    ImageDraw.Draw(hl).ellipse((-n * 0.25, -n * 0.75, n * 1.25, n * 0.42), fill=34)
    hl = ImageChops.multiply(hl.filter(ImageFilter.GaussianBlur(n * 0.06)), mask)
    return _overlay(img, hl)


def _overlay(img: Image.Image, alpha: Image.Image) -> Image.Image:
    white = Image.new("RGBA", img.size, (255, 255, 255, 0))
    white.putalpha(alpha)
    return Image.alpha_composite(img, white)


def check(d: ImageDraw.ImageDraw, pts, width: int, fill) -> None:
    d.line(pts, fill=fill, width=width, joint="curve")
    r = width // 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def big() -> Image.Image:
    n = N
    img = tile(n)
    # аркуш календаря з тінню
    sx0, sy0, sx1, sy1 = 0.21 * n, 0.27 * n, 0.79 * n, 0.81 * n
    rad = round(0.085 * n)
    shadow = Image.new("L", (n, n), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((sx0, sy0 + 0.025 * n, sx1, sy1 + 0.025 * n), radius=rad, fill=90)
    shadow = shadow.filter(ImageFilter.GaussianBlur(n * 0.025))
    dark = Image.new("RGBA", (n, n), (40, 20, 90, 0))
    dark.putalpha(shadow)
    img = Image.alpha_composite(img, dark)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((sx0, sy0, sx1, sy1), radius=rad, fill=(255, 255, 255, 255))
    # шапка аркуша
    head = Image.new("L", (n, n), 0)
    ImageDraw.Draw(head).rounded_rectangle((sx0, sy0, sx1, sy1), radius=rad, fill=255)
    cut = Image.new("L", (n, n), 0)
    ImageDraw.Draw(cut).rectangle((0, 0, n, sy0 + 0.135 * n), fill=255)
    head = ImageChops.multiply(head, cut)
    band = Image.blend(gradient(n), Image.new("RGB", (n, n), INK), 0.35).convert("RGBA")   # шапка темніша за фон
    band.putalpha(head)
    img = Image.alpha_composite(img, band)
    d = ImageDraw.Draw(img)
    # кільця
    rw, rh = 0.07 * n, 0.15 * n
    for cx in (0.37 * n, 0.63 * n):
        d.rounded_rectangle((cx - rw / 2, sy0 - 0.06 * n, cx + rw / 2, sy0 - 0.06 * n + rh),
                            radius=round(rw / 2), fill=(255, 255, 255, 255), outline=INK, width=round(0.018 * n))
    # галочка
    check(d, [(0.355 * n, 0.585 * n), (0.46 * n, 0.69 * n), (0.655 * n, 0.475 * n)], round(0.075 * n), INK)
    return img


def small() -> Image.Image:
    n = N
    img = tile(n)
    d = ImageDraw.Draw(img)
    check(d, [(0.27 * n, 0.53 * n), (0.43 * n, 0.69 * n), (0.74 * n, 0.33 * n)], round(0.15 * n), (255, 255, 255, 255))
    return img


def build() -> None:
    hi, lo = big(), small()
    frames = [(lo if s <= 24 else hi).resize((s, s), Image.LANCZOS) for s in SIZES]
    frames[-1].save(STATIC / "favicon.ico", format="ICO", sizes=[(s, s) for s in SIZES],
                    append_images=frames[:-1])
    hi.resize((256, 256), Image.LANCZOS).save(ROOT / "packaging" / "icon_preview.png")
    (STATIC / "favicon.svg").write_text(SVG, encoding="utf-8")
    print("favicon.ico:", SIZES)


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="#7c6af7"/>
      <stop offset="1" stop-color="#ec4899"/>
    </linearGradient>
  </defs>
  <rect x="1.1" y="1.1" width="29.8" height="29.8" rx="7.4" fill="url(#g)"/>
  <path d="M8.6 17l5.2 5.2 9.6-11.4" stroke="#fff" stroke-width="4.6"
        stroke-linecap="round" stroke-linejoin="round" fill="none"/>
</svg>
"""

if __name__ == "__main__":
    build()
