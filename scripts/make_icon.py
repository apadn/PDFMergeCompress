"""生成应用图标 resources/icon.ico（多尺寸）。"""

import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "resources", "icon.ico")
S = 1024


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))


def rounded_mask(size, radius):
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def build() -> Image.Image:
    # 渐变背景
    top = (0x4F, 0x8B, 0xFF)
    bottom = (0x17, 0x33, 0x7F)
    grad = Image.new("RGB", (S, S), top)
    d = ImageDraw.Draw(grad)
    for y in range(S):
        d.line([(0, y), (S, y)], fill=lerp(top, bottom, (y / S) ** 0.85))

    card = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    card.paste(grad, (0, 0), rounded_mask(S, int(S * 0.26)))

    d = ImageDraw.Draw(card, "RGBA")

    # 后层“纸”
    bx0, by0, bx1, by1 = int(S * 0.36), int(S * 0.20), int(S * 0.70), int(S * 0.64)
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=int(S * 0.03), fill=(255, 255, 255, 55))
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=int(S * 0.03), outline=(255, 255, 255, 90),
                        width=max(2, int(S * 0.006)))

    # 前层“纸”带折角
    x0, y0, x1, y1 = int(S * 0.26), int(S * 0.30), int(S * 0.66), int(S * 0.80)
    fold = int(S * 0.13)
    page = [
        (x0, y0),
        (x1 - fold, y0),
        (x1, y0 + fold),
        (x1, y1),
        (x0, y1),
    ]
    d.polygon(page, fill=(255, 255, 255, 255))
    d.polygon([(x1 - fold, y0), (x1, y0 + fold), (x1 - fold, y0 + fold)], fill=(0xC9, 0xDD, 0xFF, 255))

    # 页面上的文字行（表示可搜索文字）
    line_color = (0x8D, 0xA9, 0xD6, 255)
    lx0, lx1 = int(S * 0.32), int(S * 0.60)
    for i, ratio in enumerate((0.42, 0.50, 0.58, 0.66)):
        end = lx0 + int((lx1 - lx0) * (1.0 if i < 3 else 0.62))
        d.rounded_rectangle([lx0, int(S * ratio), end, int(S * ratio) + int(S * 0.022)],
                            radius=int(S * 0.011), fill=line_color)

    # 压缩箭头徽章
    cx, cy, r = int(S * 0.665), int(S * 0.695), int(S * 0.145)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(0x11, 0x27, 0x52, 255),
              outline=(0x6C, 0xC6, 0xFF, 255), width=max(3, int(S * 0.008)))
    aw = int(r * 0.52)
    d.line([(cx - aw, cy - int(r * 0.5)), (cx + aw, cy - int(r * 0.5))],
           fill=(0x7F, 0xD2, 0xFF, 255), width=max(4, int(S * 0.014)))
    d.line([(cx - aw, cy - int(r * 0.18)), (cx + aw, cy - int(r * 0.18))],
           fill=(0x7F, 0xD2, 0xFF, 255), width=max(4, int(S * 0.014)))
    d.line([(cx, cy + int(r * 0.08)), (cx, cy + int(r * 0.52))],
           fill=(0x7F, 0xD2, 0xFF, 255), width=max(4, int(S * 0.014)))
    d.line([(cx, cy + int(r * 0.52)), (cx - int(r * 0.22), cy + int(r * 0.26))],
           fill=(0x7F, 0xD2, 0xFF, 255), width=max(4, int(S * 0.014)))
    d.line([(cx, cy + int(r * 0.52)), (cx + int(r * 0.22), cy + int(r * 0.26))],
           fill=(0x7F, 0xD2, 0xFF, 255), width=max(4, int(S * 0.014)))

    return card


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img = build()
    sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    img.save(OUT, format="ICO", sizes=[(s, s) for s in sizes])
    img.resize((512, 512), Image.LANCZOS).save(os.path.join(ROOT, "resources", "icon.png"))
    print("icon written:", OUT)


if __name__ == "__main__":
    main()
