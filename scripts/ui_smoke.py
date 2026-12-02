"""界面冒烟测试：离屏模式验证 拖拽导入 → 自然排序 → 合并压缩 → 结果展示 全链路。

用法：python scripts/ui_smoke.py <demo目录> <输出截图前缀>
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from PySide6.QtCore import (  # noqa: E402
    QEventLoop,
    QMimeData,
    QPoint,
    QPointF,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ui import QSS, MainWindow  # noqa: E402
from core import natural_key  # noqa: E402


def wait_until(predicate, timeout=120.0):
    loop = QEventLoop()
    timer = QTimer()
    timer.setInterval(50)
    timer.timeout.connect(lambda: loop.quit() if predicate() else None)
    timer.start()
    QTimer.singleShot(int(timeout * 1000), loop.quit)
    loop.exec()
    timer.stop()


def simulate_drop(win, paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(os.path.abspath(p)) for p in paths])
    enter = QDragEnterEvent(
        QPoint(200, 200),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(win, enter)
    accepted = enter.isAccepted()
    overlay = win.overlay.isVisible()

    drop = QDropEvent(
        QPointF(200, 200),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(win, drop)
    dropped = drop.isAccepted()

    # 单独验证拖拽离开时遮罩会收起
    enter2 = QDragEnterEvent(
        QPoint(200, 200),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(win, enter2)
    QApplication.sendEvent(win, QDragLeaveEvent())
    overlay_hidden = not win.overlay.isVisible()

    return accepted, overlay, overlay_hidden, dropped


def main():
    demo = sys.argv[1]
    prefix = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "shot_ui")
    out_dir = os.path.join(ROOT, "smoke_out")
    os.makedirs(out_dir, exist_ok=True)

    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    app.processEvents()
    win.grab().save(f"{prefix}_empty.png")

    files = [os.path.join(demo, f) for f in sorted(os.listdir(demo)) if f.lower().endswith(".pdf")]
    accepted, overlay, overlay_hidden, dropped = simulate_drop(win, files)
    print(f"拖拽事件: 接受={accepted} 遮罩={overlay} 离开后隐藏={overlay_hidden} 放下={dropped}")

    wait_until(lambda: win.scanner is not None and not win.scanner.isRunning(), 60)
    app.processEvents()
    names = [i.name for i in win.infos]
    print("导入顺序:", " | ".join(names))
    print("数量:", len(win.infos))
    win.grab().save(f"{prefix}_loaded.png")

    win.sw_open.setChecked(False)
    win.dir_edit.setText(out_dir)
    win.name_edit.setText("smoke_merge")
    win.on_start_clicked()
    wait_until(lambda: win.worker is not None and not win.worker.isRunning(), 300)
    app.processEvents()

    res = win.last_result
    print("状态文本:", win.status.text())
    print("进度:", win.progress._value)
    win.grab().save(f"{prefix}_done.png")
    if res is None:
        print("SMOKE RESULT: FAIL (无结果)")
        return 1
    print(f"输出: {res.output_path}")
    print(f"页数: {res.pages}  原始: {res.in_bytes}  输出: {res.out_bytes}  压缩率: {res.ratio:.1f}%")
    print(f"警告: {res.warnings}  跳过: {res.skipped}")
    sorted_ok = names == sorted(names, key=lambda n: natural_key(n))
    print("自然排序校验:", sorted_ok)
    ok = (
        accepted
        and overlay
        and overlay_hidden
        and dropped
        and len(win.infos) == len(files)
        and sorted_ok
        and res.pages > 0
        and res.out_bytes < res.in_bytes
        and os.path.exists(res.output_path)
    )
    print("SMOKE RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
