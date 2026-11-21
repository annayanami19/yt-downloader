#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generator icon aplikasi YT DOWNLOAD.

Membuat dari kode (tanpa file sumber eksternal):
  - assets/yt-download.ico  — multi-resolusi 16/24/32/48/64/128/256 px
  - assets/icon.png         — preview 256 px

Desain: rounded square gradien hijau->biru + panah unduh putih
(dikenali universal, tetap jelas di ukuran taskbar 16-32 px).

Jalankan:  python scripts/make_icon.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"

SIZE = 1024        # kanvas kerja (di-downscale oleh Pillow saat simpan .ico)
RADIUS = 232       # sudut rounded square (gaya Windows 11)
GREEN = (34, 197, 94)    # #22c55e
BLUE = (59, 130, 246)    # #3b82f6
WHITE = (255, 255, 255, 255)

ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def make_gradient(size: int) -> Image.Image:
    """Gradien diagonal hijau -> biru (dibuat kecil lalu di-resize agar cepat)."""
    small = Image.new("RGB", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            t = (x + y) / (2 * 63)
            px[x, y] = (
                round(GREEN[0] + (BLUE[0] - GREEN[0]) * t),
                round(GREEN[1] + (BLUE[1] - GREEN[1]) * t),
                round(GREEN[2] + (BLUE[2] - GREEN[2]) * t),
            )
    return small.resize((size, size), Image.BICUBIC)


def build_icon() -> Image.Image:
    """Rakit icon: rounded square gradien + panah unduh + baki putih."""
    # Mask rounded square
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, SIZE - 1, SIZE - 1), radius=RADIUS, fill=255
    )

    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    icon.paste(make_gradient(SIZE), (0, 0), mask)

    draw = ImageDraw.Draw(icon)
    cx = SIZE // 2

    # 1. Batang panah (shaft)
    shaft_w, shaft_top, shaft_bottom = 100, 190, 590
    draw.rounded_rectangle(
        (cx - shaft_w // 2, shaft_top, cx + shaft_w // 2, shaft_bottom),
        radius=shaft_w // 2, fill=WHITE,
    )

    # 2. Kepala panah (segitiga)
    head_w, head_top, head_bottom = 360, 545, 790
    draw.polygon(
        [(cx - head_w // 2, head_top), (cx + head_w // 2, head_top),
         (cx, head_bottom)],
        fill=WHITE,
    )

    # 3. Baki (tray) di bawah
    tray_w, tray_h, tray_top = 560, 88, 862
    draw.rounded_rectangle(
        (cx - tray_w // 2, tray_top, cx + tray_w // 2, tray_top + tray_h),
        radius=tray_h // 2, fill=WHITE,
    )
    return icon


def main() -> None:
    ASSETS_DIR.mkdir(exist_ok=True)
    icon = build_icon()

    ico_path = ASSETS_DIR / "yt-download.ico"
    # bitmap_format="bmp": entri ICO disimpan sebagai BMP klasik (bukan
    # PNG-compressed). Tk iconbitmap() + taskbar Windows hanya membaca entri
    # BMP dengan andal; PNG-compressed sering diabaikan (icon tetap default).
    icon.save(ico_path, format="ICO", sizes=ICO_SIZES, bitmap_format="bmp")

    png_path = ASSETS_DIR / "icon.png"
    icon.resize((256, 256), Image.LANCZOS).save(png_path, format="PNG")

    print(f"OK: {ico_path}")
    print(f"OK: {png_path}")
    print(f"    (resolusi ICO: {', '.join(f'{w}x{h}' for w, h in ICO_SIZES)})")
    print("    (format entri: BMP — kompatibel Tk iconbitmap & taskbar)")


if __name__ == "__main__":
    main()
