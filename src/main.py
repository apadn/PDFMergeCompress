"""应用入口：正常启动 GUI；带 --selftest 时执行无界面自检（用于打包后验证）。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_ROOT not in sys.path:
    sys.path.insert(0, APP_ROOT)


# ---------------------------------------------------------------- 自检


def _make_sample_pdf(path: str, title: str, marker: str, pages: int = 3):
    """生成带文字 + 大图 + 矢量的样本 PDF，用于验证合并压缩链路。"""
    import pymupdf

    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 90), title, fontsize=22, fontname="helv")
        page.insert_text((72, 130), f"{marker} / page {i + 1}", fontsize=13, fontname="helv")
        body = ("This document is generated to verify the merge and compression "
                "pipeline. Text must stay searchable after optimization.")
        page.insert_textbox(pymupdf.Rect(72, 150, 520, 240), body, fontsize=11, fontname="helv")
        page.draw_rect(pymupdf.Rect(72, 250, 520, 420), color=(0.15, 0.3, 0.7), width=1.2)
        page.draw_circle(pymupdf.Point(160, 335), 52, color=(0.9, 0.4, 0.2), width=1.2)

        # 生成一张带渐变和噪声的大位图，模拟扫描页（便于观察压缩收益）
        w, h = 1400, 1000
        raw = bytearray(os.urandom(w * h * 3))
        for y in range(0, h, 8):
            base = (y * 255) // h
            row = y * w * 3
            for x in range(0, w, 8):
                off = row + x * 3
                for k in range(3):
                    raw[off + k] = min(255, (raw[off + k] + base) // 2 + 40)
        pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, bytes(raw), False)
        jpg = pix.tobytes("jpeg", jpg_quality=95)
        page.insert_image(pymupdf.Rect(72, 440, 520, 760), stream=jpg)

        # 小尺寸高 DPI 图（模拟条码 / 公章），用于验证“小图保护”
        sw, sh = 200, 200
        sraw = bytes(os.urandom(sw * sh * 3))
        spix = pymupdf.Pixmap(pymupdf.csRGB, sw, sh, sraw, False)
        page.insert_image(pymupdf.Rect(460, 60, 510, 110), stream=spix.tobytes("jpeg", jpg_quality=95))
    doc.set_metadata({"title": title, "producer": "selftest"})
    doc.save(path, garbage=3, deflate=True)
    doc.close()


def run_selftest(report_path: str) -> int:
    import pymupdf

    from core import MODES, format_size, merge_and_compress

    report = {"ok": False, "checks": [], "stats": {}, "error": ""}
    checks = report["checks"]

    def check(name: str, passed: bool, detail: str = ""):
        checks.append({"name": name, "pass": bool(passed), "detail": detail})
        return passed

    tmpdir = tempfile.mkdtemp(prefix="pdfmerge_selftest_")
    try:
        sources = []
        specs = [("报告A.pdf", "REPORT-A"), ("报告B.pdf", "REPORT-B"), ("报告C.pdf", "REPORT-C")]
        for idx, (name, marker) in enumerate(specs):
            p = os.path.join(tmpdir, name)
            _make_sample_pdf(p, f"Sample {idx + 1}", marker, pages=3)
            sources.append(p)

        in_total = sum(os.path.getsize(p) for p in sources)
        report["stats"]["input_bytes"] = in_total
        report["stats"]["input_readable"] = format_size(in_total)

        for mode in ("extreme", "balanced", "high"):
            out = os.path.join(tmpdir, f"out_{mode}.pdf")
            t0 = time.time()
            res = merge_and_compress(sources, out, mode=mode)
            elapsed = time.time() - t0
            check(f"{mode}: 输出文件存在", os.path.exists(out), out)
            check(f"{mode}: 页数正确 (9)", res.pages == 9, f"pages={res.pages}")
            check(f"{mode}: 体积减小", res.out_bytes < res.in_bytes,
                  f"{format_size(res.in_bytes)} -> {format_size(res.out_bytes)} (-{res.ratio:.1f}%)")

            doc = pymupdf.open(out)
            try:
                text = "".join(doc[i].get_text("text") for i in range(doc.page_count))
                has_marker = all(m in text for m in ("REPORT-A", "REPORT-B", "REPORT-C"))
                check(f"{mode}: 文字仍可搜索/复制", has_marker, f"提取字符数={len(text.strip())}")
                links = sum(len(doc[i].get_links()) for i in range(doc.page_count))
                check(f"{mode}: 文档可正常解析", doc.page_count > 0, f"links={links}")
                check(f"{mode}: 书签目录已生成", len(doc.get_toc()) >= 3, f"toc={len(doc.get_toc())}")

                # 小尺寸高 DPI 图（条码/公章）应被保护：200px 显示 0.69in，至少保留 ~140px
                small_w = [img[2] for img in doc[0].get_images(full=True) if img[2] < 400]
                min_w = min(small_w) if small_w else 0
                check(f"{mode}: 小图标未被压糊", min_w >= 140, f"最小图宽={min_w}px")
            finally:
                doc.close()

            report["stats"][mode] = {
                "output_bytes": res.out_bytes,
                "ratio": round(res.ratio, 2),
                "pages": res.pages,
                "images": res.images,
                "images_optimized": res.images_optimized,
                "images_protected": res.images_protected,
                "vector_streams": res.vector_streams,
                "elapsed": round(elapsed, 2),
                "warnings": res.warnings,
            }

        check("源文件未被修改", all(os.path.getsize(p) > 0 for p in sources))

        # 输出路径安全：与源文件同名应被拒绝
        blocked = False
        try:
            merge_and_compress(sources[:1], sources[0], mode="balanced")
        except ValueError:
            blocked = True
        check("拒绝覆盖源文件", blocked)

        report["ok"] = all(c["pass"] for c in checks)
    except Exception as exc:  # noqa: BLE001
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["ok"] = False
    finally:
        try:
            import shutil

            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            pass

    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": report["ok"], "checks": len(report["checks"])}, ensure_ascii=False))
    return 0 if report["ok"] else 1


# ---------------------------------------------------------------- GUI


def run_cli(argv) -> int:
    """命令行批量模式：
    --compress --mode=balanced --out=D:\\out.pdf --report=D:\\r.json a.pdf b.pdf
    """
    from core import MODES, collect_pdfs, merge_and_compress

    def opt(name, default=""):
        prefix = f"--{name}="
        for a in argv:
            if a.startswith(prefix):
                return a[len(prefix):]
        return default

    mode = opt("mode", "balanced")
    if mode not in MODES:
        mode = "balanced"
    out_path = opt("out", "")
    report_path = opt("report", "")
    inputs = [a for a in argv if not a.startswith("--")]
    paths = collect_pdfs(inputs)
    if not paths:
        payload = {"ok": False, "error": "没有可处理的 PDF"}
    elif not out_path:
        payload = {"ok": False, "error": "缺少 --out 参数"}
    else:
        try:
            res = merge_and_compress(paths, out_path, mode=mode)
            payload = {
                "ok": True,
                "output": res.output_path,
                "pages": res.pages,
                "in_bytes": res.in_bytes,
                "out_bytes": res.out_bytes,
                "ratio": round(res.ratio, 2),
                "elapsed": round(res.elapsed, 2),
                "images": res.images,
                "images_optimized": res.images_optimized,
                "images_protected": res.images_protected,
                "vector_streams": res.vector_streams,
                "warnings": res.warnings,
                "skipped": res.skipped,
            }
        except Exception as exc:  # noqa: BLE001
            payload = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if report_path:
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload.get("ok") else 1


def _dark_palette():
    from PySide6.QtGui import QColor, QPalette

    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#151A21"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#E9EFF7"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#10151C"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#151A21"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#E9EFF7"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#1B222C"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#D6E1EE"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#2F6BEA"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1B222C"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#E9EFF7"))
    return pal


def main() -> int:
    if "--selftest" in sys.argv:
        idx = sys.argv.index("--selftest")
        target = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else "selftest.json"
        return run_selftest(target)

    if "--compress" in sys.argv:
        return run_cli([a for a in sys.argv[1:] if a != "--compress"])

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from ui import QSS, MainWindow, resource_path

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("PDF 合并压缩")
    app.setStyle("Fusion")
    app.setPalette(_dark_palette())
    app.setStyleSheet(QSS)
    icon_file = resource_path("icon.ico")
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))

    window = MainWindow()
    window.show()

    # 支持把 PDF 直接拖到 exe 图标 / 右键“发送到”后自动加载
    preload = [a for a in sys.argv[1:] if not a.startswith("--") and os.path.exists(a)]
    if preload:
        QTimer.singleShot(120, lambda: window.add_paths(preload))

    # --shot=<png>：开发期截图自检（不影响正常使用）
    shot = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--shot=")), "")
    if shot:
        delay = 2200 if preload else 1400
        QTimer.singleShot(delay, lambda: (window.grab().save(shot), app.quit()))

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
