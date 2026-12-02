"""生成演示用 PDF（用于界面截图与手工试用）。"""

import os
import sys

import pymupdf


def make(path, title, pages=2, hue=0.0):
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((64, 96), title, fontsize=26, fontname="helv", color=(0.1, 0.2, 0.45))
        page.insert_text((64, 130), f"Page {i + 1} / {pages}", fontsize=12, fontname="helv",
                         color=(0.4, 0.45, 0.55))
        for k in range(9):
            y = 180 + k * 26
            page.draw_line((64, y), (64 + 300 + (k * 37) % 160, y),
                           color=(0.72, 0.76, 0.82), width=1)
        page.draw_rect(pymupdf.Rect(64, 430, 531, 700), color=(0.2 + hue, 0.35, 0.75), width=1.2)
        w, h = 1200, 900
        raw = bytearray(os.urandom(w * h * 3))
        for y in range(0, h, 6):
            base = int(120 + 100 * y / h)
            row = y * w * 3
            for x in range(0, w, 6):
                off = row + x * 3
                raw[off] = min(255, (raw[off] + base) // 2 + int(60 * hue))
                raw[off + 1] = min(255, (raw[off + 1] + base) // 2)
                raw[off + 2] = min(255, (raw[off + 2] + base) // 2 + 20)
        pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, bytes(raw), False)
        jpg = pix.tobytes("jpeg", jpg_quality=92)
        page.insert_image(pymupdf.Rect(64, 430, 531, 700), stream=jpg)
    doc.set_metadata({"title": title, "producer": "demo"})
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    print("written", path, os.path.getsize(path))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.environ["TEMP"], "pdfdemo")
    os.makedirs(out, exist_ok=True)
    items = [
        ("项目周报_第1期.pdf", "Weekly Report 1", 3, 0.0),
        ("项目周报_第2期.pdf", "Weekly Report 2", 2, 0.1),
        ("项目周报_第10期.pdf", "Weekly Report 10", 2, 0.2),
        ("会议纪要 2026.pdf", "Meeting Notes", 1, 0.3),
    ]
    for name, title, pages, hue in items:
        make(os.path.join(out, name), title, pages, hue)
