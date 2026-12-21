"""Gera o ícone do PADRONIZA (PNG em vários tamanhos e .ico para o Windows).

Desenho vetorial original: folha de documento com linhas de texto e uma tabela,
sobre um quadrado arredondado azul-marinho, com um selo de conferência (✓).
Cada tamanho é desenhado separadamente, para ficar nítido também em 16 px.

Uso: python scripts/make_icon.py   (requer: pip install cairocffi pillow)
"""

from __future__ import annotations

import io
import math
from pathlib import Path

import cairocffi as cairo
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "src" / "padroniza" / "ui" / "assets"
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256, 512)

NAVY_TOP = (0x23, 0x42, 0x68)
NAVY_BOTTOM = (0x12, 0x24, 0x3A)
BLUE = (0x39, 0x85, 0xD6)
GREEN = (0x1F, 0xA8, 0x6B)
PAPER = (0xFF, 0xFF, 0xFF)
FOLD = (0xD5, 0xDF, 0xEC)
INK = (0x9A, 0xA9, 0xBC)


def _rgb(c: tuple[int, int, int], a: float = 1.0) -> tuple[float, float, float, float]:
    return c[0] / 255, c[1] / 255, c[2] / 255, a


def _rounded(ctx: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def draw(size: int) -> Image.Image:
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surface)
    s = size / 256.0
    ctx.scale(s, s)
    small = size <= 24

    # Fundo: quadrado arredondado com degradê azul-marinho.
    grad = cairo.LinearGradient(0, 0, 0, 256)
    grad.add_color_stop_rgba(0, *_rgb(NAVY_TOP))
    grad.add_color_stop_rgba(1, *_rgb(NAVY_BOTTOM))
    _rounded(ctx, 8, 8, 240, 240, 52)
    ctx.set_source(grad)
    ctx.fill()

    # Folha com canto dobrado.
    x0, y0, w, h, fold = 62, 38, 132, 172, 34
    ctx.move_to(x0, y0)
    ctx.line_to(x0 + w - fold, y0)
    ctx.line_to(x0 + w, y0 + fold)
    ctx.line_to(x0 + w, y0 + h)
    ctx.line_to(x0, y0 + h)
    ctx.close_path()
    ctx.set_source_rgba(*_rgb(PAPER))
    ctx.fill()
    ctx.move_to(x0 + w - fold, y0)
    ctx.line_to(x0 + w - fold, y0 + fold)
    ctx.line_to(x0 + w, y0 + fold)
    ctx.close_path()
    ctx.set_source_rgba(*_rgb(FOLD))
    ctx.fill()

    # Faixa de título (cabeçalho padronizado).
    ctx.set_source_rgba(*_rgb(BLUE))
    _rounded(ctx, x0 + 16, y0 + 20, 62 if not small else 70, 12 if not small else 18, 4)
    ctx.fill()

    if not small:
        # Linhas de texto.
        ctx.set_source_rgba(*_rgb(INK))
        for i, length in enumerate((96, 84, 92)):
            _rounded(ctx, x0 + 16, y0 + 46 + i * 15, length, 7, 3.5)
            ctx.fill()
        # Tabela.
        tx, ty, tw, th = x0 + 16, y0 + 96, 100, 54
        ctx.set_source_rgba(*_rgb(BLUE, 0.18))
        ctx.rectangle(tx, ty, tw, 14)
        ctx.fill()
        ctx.set_source_rgba(*_rgb(INK))
        ctx.set_line_width(3)
        ctx.rectangle(tx, ty, tw, th)
        for k in (1, 2):
            ctx.move_to(tx, ty + 14 + (th - 14) * k / 3)
            ctx.line_to(tx + tw, ty + 14 + (th - 14) * k / 3)
        ctx.move_to(tx + tw * 0.38, ty)
        ctx.line_to(tx + tw * 0.38, ty + th)
        ctx.stroke()
    else:
        ctx.set_source_rgba(*_rgb(INK))
        for i in range(3):
            _rounded(ctx, x0 + 16, y0 + 56 + i * 26, 96, 14, 5)
            ctx.fill()

    # Selo de conferência com ✓.
    cx, cy, r = 186, 190, 46
    ctx.arc(cx, cy, r + 8, 0, 2 * math.pi)
    ctx.set_source_rgba(*_rgb(NAVY_BOTTOM))
    ctx.fill()
    ctx.arc(cx, cy, r, 0, 2 * math.pi)
    ctx.set_source_rgba(*_rgb(GREEN))
    ctx.fill()
    ctx.set_source_rgba(*_rgb(PAPER))
    ctx.set_line_width(14 if not small else 18)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.move_to(cx - 21, cy + 1)
    ctx.line_to(cx - 6, cy + 16)
    ctx.line_to(cx + 22, cy - 14)
    ctx.stroke()

    surface.flush()
    png = io.BytesIO()
    surface.write_to_png(png)
    png.seek(0)
    return Image.open(png).convert("RGBA")


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    images = {size: draw(size) for size in SIZES}
    images[256].save(ASSETS / "padroniza.png")
    images[512].save(ASSETS / "padroniza_512.png")
    ico_sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    base = images[256]
    base.save(
        ASSETS / "padroniza.ico",
        format="ICO",
        sizes=[(s, s) for s in ico_sizes],
        append_images=[images[s] for s in ico_sizes if s != 256],
    )
    print("Ícones gerados em", ASSETS)


if __name__ == "__main__":
    main()
