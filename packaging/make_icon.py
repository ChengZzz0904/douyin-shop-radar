#!/usr/bin/env python3
"""Generate crisp multi-resolution Windows icon (packaging/icon.ico) matching brand.svg（抖店对标雷达）."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "icon.ico"


def _cubic(p0, p1, p2, p3, steps: int = 16):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _gradient_rect(size: int, c_tl: tuple[int, int, int], c_br: tuple[int, int, int]) -> Image.Image:
    grad = Image.new("RGBA", (2, 2))
    mid = tuple((a + b) // 2 for a, b in zip(c_tl, c_br))
    grad.putpixel((0, 0), (*c_tl, 255))
    grad.putpixel((1, 0), mid + (255,))
    grad.putpixel((0, 1), mid + (255,))
    grad.putpixel((1, 1), (*c_br, 255))
    return grad.resize((size, size), Image.Resampling.BILINEAR)


def _fill_masked(base: Image.Image, draw_fn, c_tl: tuple[int, int, int], c_br: tuple[int, int, int]) -> None:
    s = base.width
    mask = Image.new("L", (s, s), 0)
    draw_fn(ImageDraw.Draw(mask))
    grad = _gradient_rect(s, c_tl, c_br)
    base.paste(grad, (0, 0), mask)


def _scale_pts(pts: list[tuple[float, float]], k: float) -> list[tuple[float, float]]:
    return [(x * k, y * k) for x, y in pts]


def render_icon(size: int = 256) -> Image.Image:
    """抖店对标雷达：和 webapp/brand.svg 同一张图（深色底、三圈雷达、珊瑚色扫描扇、一个亮点）。"""
    scale = 4
    s = size * scale
    k = s / 64.0
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    _fill_masked(
        img,
        lambda d: d.rounded_rectangle((2 * k, 2 * k, 62 * k, 62 * k), radius=15 * k, fill=255),
        (31, 36, 51),
        (11, 13, 20),
    )
    over = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    d.rounded_rectangle((2.5 * k, 2.5 * k, 61.5 * k, 61.5 * k), radius=14.5 * k,
                        outline=(255, 255, 255, 36), width=max(2, round(1.0 * k)))
    cx, cy = 32 * k, 34 * k
    for r, alpha in ((20, 56), (13, 82), (6, 115)):
        d.ellipse((cx - r * k, cy - r * k, cx + r * k, cy + r * k), outline=(255, 255, 255, alpha), width=max(2, round(2 * k)))
    img = Image.alpha_composite(img, over)

    # 扫描扇：从 12 点方向顺时针扫到约 1 点半（和 brand.svg 的 path 一致）
    _fill_masked(
        img,
        lambda d: d.pieslice((cx - 20 * k, cy - 20 * k, cx + 20 * k, cy + 20 * k), start=-90, end=-20.8, fill=255),
        (255, 125, 84),
        (244, 63, 94),
    )
    dots = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(dots)
    d.ellipse((cx - 2.6 * k, cy - 2.6 * k, cx + 2.6 * k, cy + 2.6 * k), fill=(255, 255, 255, 255))
    bx, by = 44.5 * k, 21.5 * k
    d.ellipse((bx - 3.4 * k, by - 3.4 * k, bx + 3.4 * k, by + 3.4 * k), fill=(255, 227, 214, 255))
    img = Image.alpha_composite(img, dots)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    base = render_icon(256)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base.save(OUT, format="ICO", sizes=sizes)
    print(f"Generated {OUT}")


if __name__ == "__main__":
    main()
