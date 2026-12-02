"""界面层：PySide6 实现，无边框感卡片 + 深色主题。"""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from core import (
    APP_NAME,
    APP_VERSION,
    MODES,
    Cancelled,
    PdfInfo,
    collect_pdfs,
    format_size,
    inspect_pdf,
    merge_and_compress,
    natural_key,
    unique_output_path,
)

# ---------------------------------------------------------------- 主题

C = {
    "bg": "#0F1319",
    "panel": "#151A21",
    "row": "#141A22",
    "row_hover": "#1A222C",
    "row_sel": "#1B2740",
    "border": "#232B35",
    "border_soft": "#1F2731",
    "text": "#E9EFF7",
    "sub": "#8695A8",
    "muted": "#6B7A8D",
    "accent": "#4C8DFF",
    "accent_deep": "#2F6BEA",
    "ok": "#3DD68C",
    "warn": "#E6B44A",
    "danger": "#FF6B6B",
}

QSS = f"""
QWidget {{
    color: {C['text']};
    font-family: "Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif;
    font-size: 13px;
}}
#Root {{ background: {C['bg']}; }}
#Card {{ background: {C['panel']}; border: 1px solid {C['border']}; border-radius: 14px; }}
#Soft {{ background: #10151C; border: 1px solid {C['border']}; border-radius: 10px; }}

QLabel#AppTitle {{ font-size: 17px; font-weight: 600; }}
QLabel#AppSub {{ color: {C['sub']}; font-size: 11.5px; }}
QLabel#CardTitle {{ font-size: 13.5px; font-weight: 600; color: {C['text']}; }}
QLabel#Hint {{ color: {C['muted']}; font-size: 11.5px; }}
QLabel#FieldLabel {{ color: {C['sub']}; font-size: 11.5px; }}
QLabel#StatLabel {{ color: {C['muted']}; font-size: 11px; }}
QLabel#StatValue {{ font-size: 18px; font-weight: 600; color: {C['text']}; }}
QLabel#Status {{ color: {C['sub']}; font-size: 11.5px; }}
QLabel#CountPill {{
    background: #1B2430; color: #9FB0C4; border-radius: 9px;
    padding: 1px 9px; font-size: 11px;
}}

QPushButton {{
    background: #1B222C; border: 1px solid #29323D; border-radius: 8px;
    padding: 6px 13px; color: #CFDBE9; font-size: 12px;
}}
QPushButton:hover {{ background: #212B37; border-color: #36434F; color: #E6EEF8; }}
QPushButton:pressed {{ background: #161D26; }}
QPushButton:disabled {{ color: #51606F; background: #131922; border-color: #1F262F; }}

QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; color: {C['sub']}; }}
QPushButton#Ghost:hover {{ background: #1B222C; border-color: #29323D; color: #E0E9F4; }}

QPushButton#Primary {{
    background: {C['accent_deep']}; border: 1px solid #3F7BF2; color: #FFFFFF;
    font-size: 14.5px; font-weight: 600; border-radius: 10px;
}}
QPushButton#Primary:hover {{ background: #3A78F2; }}
QPushButton#Primary:pressed {{ background: #2A61D6; }}
QPushButton#Primary:disabled {{ background: #1B2A44; border-color: #24344F; color: #6A83A8; }}

QPushButton#Danger {{ background: #3A1F25; border: 1px solid #6B3540; color: #FFB4B4; font-size: 14.5px; font-weight: 600; border-radius: 10px; }}
QPushButton#Danger:hover {{ background: #47252C; }}

QPushButton#Seg {{
    background: transparent; border: none; color: #93A3B7;
    padding: 8px 0; border-radius: 8px; font-size: 13px;
}}
QPushButton#Seg:hover {{ color: #D7E3F2; background: #1A212B; }}
QPushButton#Seg:checked {{
    background: #22314E; color: #DCEBFF; font-weight: 600; border: 1px solid #3A64B8;
}}

QLineEdit {{
    background: #10151C; border: 1px solid #29323D; border-radius: 8px;
    padding: 7px 10px; color: {C['text']}; font-size: 12.5px;
    selection-background-color: {C['accent_deep']};
}}
QLineEdit:focus {{ border-color: #3F7BF2; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border: none; }}

QStackedWidget {{ background: transparent; }}

QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2C3744; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #3A4756; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMenu {{
    background: #161C24; border: 1px solid #2A3340; border-radius: 8px; padding: 6px;
}}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; color: #D5E0EC; }}
QMenu::item:selected {{ background: #22314E; }}

QMessageBox {{ background: {C['panel']}; }}
QMessageBox QLabel {{ color: {C['text']}; }}
"""


# ---------------------------------------------------------------- 资源路径


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "resources", name)


# ---------------------------------------------------------------- 基础控件


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")


class Switch(QWidget):
    """自绘开关，替代 QCheckBox 以保持统一的深色质感。"""

    toggled = Signal(bool)

    def __init__(self, text: str, checked: bool = True, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._pos = 1.0 if checked else 0.0
        self._text = text
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(24)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        fm = QFontMetrics(self.font())
        self.setMinimumWidth(fm.horizontalAdvance(text) + 58)

    def knob(self) -> float:
        return self._pos

    def set_knob(self, value: float):
        self._pos = value
        self.update()

    knob = Property(float, knob, set_knob)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, value: bool):
        if value == self._checked:
            return
        self._checked = value
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if value else 0.0)
        self._anim.start()
        self.toggled.emit(value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)
        super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fm = QFontMetrics(self.font())
        track_w, track_h = 34, 19
        x = self.width() - track_w
        y = (self.height() - track_h) / 2
        track = QPainterPath()
        track.addRoundedRect(QRectF(x, y, track_w, track_h), track_h / 2, track_h / 2)
        on = QColor(C["accent_deep"])
        off = QColor("#232C38")
        # 渐变混合
        mix = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
        )
        p.fillPath(track, mix)
        p.setPen(QPen(QColor("#2F3A48") if self._pos < 0.5 else QColor("#4C8DFF"), 1))
        p.drawPath(track)
        d = track_h - 6
        knob_x = x + 3 + (track_w - track_h) * self._pos
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF") if self._pos > 0.5 else QColor("#A9B7C8"))
        p.drawEllipse(QRectF(knob_x, y + 3, d, d))
        p.setPen(QColor(C["sub"] if not self._checked else C["text"]))
        f = self.font()
        f.setPixelSize(12)
        p.setFont(f)
        p.drawText(QRectF(0, 0, x - 10, self.height()),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self._text)
        p.end()


class Segmented(QWidget):
    changed = Signal(str)

    def __init__(self, options, value: str, parent=None):
        super().__init__(parent)
        box = QFrame(self)
        box.setObjectName("Soft")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(box)
        inner = QHBoxLayout(box)
        inner.setContentsMargins(4, 4, 4, 4)
        inner.setSpacing(4)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons = {}
        for key, label in options:
            btn = QPushButton(label)
            btn.setObjectName("Seg")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            btn.clicked.connect(lambda _=False, k=key: self._select(k))
            self._group.addButton(btn)
            inner.addWidget(btn, 1)
            self._buttons[key] = btn
        self._buttons[value].setChecked(True)
        self._value = value

    def value(self) -> str:
        return self._value

    def _select(self, key: str):
        if key == self._value:
            return
        self._value = key
        self._buttons[key].setChecked(True)
        self.changed.emit(key)


class ProgressLine(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self.setFixedHeight(8)

    def setValue(self, value: float):
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 3.5, 3.5)
        p.fillPath(path, QColor("#1C242F"))
        if self._value > 0:
            w = max(7.0, r.width() * self._value / 100.0)
            fill = QRectF(r.left(), r.top(), w, r.height())
            fp = QPainterPath()
            fp.addRoundedRect(fill, 3.5, 3.5)
            grad = QLinearGradient(fill.left(), 0, fill.right(), 0)
            grad.setColorAt(0.0, QColor("#3F7BF2"))
            grad.setColorAt(1.0, QColor("#63C8FF"))
            p.fillPath(fp, grad)
        p.end()


class DropHint(QFrame):
    """空列表时的拖放提示区。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Soft")
        self.setStyleSheet(
            f"#Soft {{ background: #11161D; border: 1px dashed #2C3745; border-radius: 12px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(10)
        lay.addStretch(1)

        icon = QLabel()
        icon.setPixmap(self._make_icon())
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(icon)

        t1 = QLabel("拖拽 PDF 到这里")
        t1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t1.setStyleSheet(f"color: {C['text']}; font-size: 14.5px; font-weight: 600;")
        lay.addWidget(t1)

        t2 = QLabel("支持多选文件、整个文件夹，或从资源管理器直接拖入")
        t2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t2.setStyleSheet(f"color: {C['muted']}; font-size: 11.5px;")
        lay.addWidget(t2)

        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_file = QPushButton("选择文件")
        self.btn_file.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.btn_file)
        self.btn_dir = QPushButton("选择文件夹")
        self.btn_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.btn_dir)
        row.addStretch(1)
        lay.addSpacing(4)
        lay.addLayout(row)
        lay.addStretch(1)

    @staticmethod
    def _make_icon() -> QPixmap:
        pm = QPixmap(64, 64)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#3F7BF2"), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(QColor("#16233A"))
        path = QPainterPath()
        path.moveTo(20, 12)
        path.lineTo(36, 12)
        path.lineTo(46, 22)
        path.lineTo(46, 46)
        path.quadTo(46, 52, 40, 52)
        path.lineTo(20, 52)
        path.quadTo(14, 52, 14, 46)
        path.lineTo(14, 18)
        path.quadTo(14, 12, 20, 12)
        p.drawPath(path)
        p.setPen(QPen(QColor("#63C8FF"), 3))
        p.drawLine(36, 12, 36, 22)
        p.drawLine(36, 22, 46, 22)
        p.setPen(QPen(QColor("#63C8FF"), 3))
        p.drawLine(30, 28, 30, 40)
        p.drawLine(30, 40, 25, 35)
        p.drawLine(30, 40, 35, 35)
        p.end()
        return pm


# ---------------------------------------------------------------- 文件列表


class PdfRowDelegate(QStyledItemDelegate):
    ROW_H = 66

    def __init__(self, parent=None):
        super().__init__(parent)
        self.shared_dir = ""

    def sizeHint(self, option, index):
        return QSize(240, self.ROW_H)

    def paint(self, painter: QPainter, option, index):
        info: PdfInfo = index.data(Qt.ItemDataRole.UserRole)
        if info is None:
            return
        r = QRectF(option.rect).adjusted(0, 3, 0, 3)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg = QColor(C["row_sel"] if selected else (C["row_hover"] if hover else C["row"]))
        border = QColor("#3E68B0" if selected else ("#2A3440" if hover else C["border_soft"]))
        path = QPainterPath()
        path.addRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        painter.fillPath(path, bg)
        painter.setPen(QPen(border, 1))
        painter.drawPath(path)

        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(C["accent"]))
            painter.drawRoundedRect(QRectF(r.left() + 1.5, r.top() + 15, 3, r.height() - 30), 1.5, 1.5)

        # 序号徽标
        cx, cy = r.left() + 31, r.center().y()
        badge = QPainterPath()
        badge.addEllipse(QRectF(cx - 13, cy - 13, 26, 26))
        painter.fillPath(badge, QColor("#1E3352" if selected else "#1B222C"))
        painter.setPen(QPen(QColor("#4C8DFF" if selected else "#33404E"), 1))
        painter.drawPath(badge)
        f = QFont(self._family(painter))
        f.setPixelSize(11)
        f.setBold(True)
        painter.setFont(f)
        painter.setPen(QColor("#BFD7FF" if selected else "#8FA1B6"))
        painter.drawText(QRectF(cx - 13, cy - 13, 26, 26), Qt.AlignmentFlag.AlignCenter,
                         str(index.row() + 1))

        # 右侧状态
        right_pad = 16.0
        tag = ""
        tag_color = QColor(C["sub"])
        if info.error:
            tag = "无法读取"
            tag_color = QColor(C["danger"])
        elif info.encrypted:
            tag = "已加密"
            tag_color = QColor(C["warn"])
        tag_w = 0.0
        if tag:
            f = QFont(self._family(painter))
            f.setPixelSize(10)
            painter.setFont(f)
            tag_w = QFontMetrics(f).horizontalAdvance(tag) + 18
            tr = QRectF(r.right() - right_pad - tag_w, cy - 10, tag_w, 20)
            tp = QPainterPath()
            tp.addRoundedRect(tr, 6, 6)
            c = QColor(tag_color)
            c.setAlpha(28)
            painter.fillPath(tp, c)
            painter.setPen(QPen(QColor(tag_color.red(), tag_color.green(), tag_color.blue(), 120), 1))
            painter.drawPath(tp)
            painter.setPen(tag_color)
            painter.drawText(tr, Qt.AlignmentFlag.AlignCenter, tag)
            right_pad += tag_w + 12

        text_left = cx + 22
        text_w = max(40.0, r.right() - right_pad - text_left)

        # 文件名
        f = QFont(self._family(painter))
        f.setPixelSize(12)
        f.setBold(True)
        painter.setFont(f)
        painter.setPen(QColor(C["muted"] if info.error else C["text"]))
        name = QFontMetrics(f).elidedText(info.name, Qt.TextElideMode.ElideMiddle, int(text_w))
        painter.drawText(QRectF(text_left, r.top() + 13, text_w, 18),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), name)

        # 元信息
        f2 = QFont(self._family(painter))
        f2.setPixelSize(10)
        painter.setFont(f2)
        painter.setPen(QColor(C["muted"]))
        if info.error:
            meta = info.error
        else:
            meta = f"{info.pages} 页 · {format_size(info.size)}"
            if info.folder and info.folder != self.shared_dir:
                meta += f"  ·  {info.folder}"
        meta = QFontMetrics(f2).elidedText(meta, Qt.TextElideMode.ElideMiddle, int(text_w))
        painter.drawText(QRectF(text_left, r.top() + 33, text_w, 16),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), meta)
        painter.restore()

    @staticmethod
    def _family(painter: QPainter) -> str:
        return "Microsoft YaHei UI"


class FileList(QListWidget):
    orderChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragDropOverwriteMode(False)
        self.setDropIndicatorShown(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setItemDelegate(PdfRowDelegate(self))
        self.setStyleSheet("QListWidget{background:transparent;border:none;}")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.ignore()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.ignore()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            event.ignore()
            return
        super().dropEvent(event)
        self.orderChanged.emit()


# ---------------------------------------------------------------- 后台线程


class ScanWorker(QThread):
    scanned = Signal(object)
    finishedAll = Signal(int)

    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.paths = list(paths)
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        count = 0
        for p in self.paths:
            if self._stop:
                break
            self.scanned.emit(inspect_pdf(p))
            count += 1
        self.finishedAll.emit(count)


class ConvertWorker(QThread):
    tick = Signal(int, str, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, paths, out_path, mode, subset, bookmarks, parent=None):
        super().__init__(parent)
        self.paths = list(paths)
        self.out_path = out_path
        self.mode = mode
        self.subset = subset
        self.bookmarks = bookmarks
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            result = merge_and_compress(
                self.paths,
                self.out_path,
                mode=self.mode,
                subset_fonts=self.subset,
                make_bookmarks=self.bookmarks,
                progress=lambda p, s, d: self.tick.emit(p, s, d),
                cancel=lambda: self._cancel,
            )
            self.done.emit(result)
        except Cancelled:
            self.failed.emit("__cancelled__")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


# ---------------------------------------------------------------- 主窗口


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  v{APP_VERSION}")
        icon_file = resource_path("icon.ico")
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))
        self.resize(1180, 772)
        self.setMinimumSize(1000, 660)
        self.setAcceptDrops(True)

        self.infos: "list[PdfInfo]" = []
        self.user_reordered = False
        self.manual_output = False
        self.worker: "ConvertWorker | None" = None
        self.scanner: "ScanWorker | None" = None
        self.last_result = None
        self.mode_key = "balanced"
        self.status_override = ""

        self._creep = QTimer(self)
        self._creep.setInterval(220)
        self._creep.timeout.connect(self._creep_progress)
        self._creep_cap = 0

        self._build_ui()
        self._apply_dark_titlebar()
        self._refresh_ui_state()

    # ------------------------------------------------------------ 构建
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(20, 16, 20, 18)
        outer.setSpacing(14)

        outer.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_list_card(), 1)
        body.addWidget(self._build_settings_card(), 0)
        outer.addLayout(body, 1)

        outer.addWidget(self._build_bottom_card())

        self.overlay = DropOverlay(root)
        self.overlay.hide()

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)

        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setPixmap(self._render_logo(40))
        logo.setStyleSheet("background: transparent;")
        row.addWidget(logo)

        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel(APP_NAME)
        t.setObjectName("AppTitle")
        col.addWidget(t)
        s = QLabel("本地处理 · 不上传云端 · 原文件只读保护")
        s.setObjectName("AppSub")
        col.addWidget(s)
        row.addLayout(col)
        row.addStretch(1)

        badge = QLabel("Windows 10 / 11 · v" + APP_VERSION)
        badge.setStyleSheet(
            "color:#7E8FA4; font-size:11px; border:1px solid #232B35; border-radius:10px; padding:3px 10px;"
        )
        row.addWidget(badge)
        return row

    def _build_list_card(self) -> QWidget:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 12)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel("待合并文件")
        title.setObjectName("CardTitle")
        top.addWidget(title)
        self.count_pill = QLabel("0 份")
        self.count_pill.setObjectName("CountPill")
        top.addWidget(self.count_pill)
        top.addStretch(1)

        self.btn_sort = QPushButton("自然排序")
        self.btn_sort.setObjectName("Ghost")
        self.btn_sort.setToolTip("按文件名自然升序（数字按数值、中文按拼音）")
        self.btn_sort.setCursor(Qt.CursorShape.PointingHandCursor)
        top.addWidget(self.btn_sort)

        self.btn_add_dir = QPushButton("添加文件夹")
        self.btn_add_dir.setObjectName("Ghost")
        self.btn_add_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        top.addWidget(self.btn_add_dir)

        self.btn_add = QPushButton("添加 PDF")
        self.btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        top.addWidget(self.btn_add)
        lay.addLayout(top)

        self.stack = QStackedWidget()
        self.drop_hint = DropHint()
        self.list = FileList()
        self.stack.addWidget(self.drop_hint)
        self.stack.addWidget(self.list)
        lay.addWidget(self.stack, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        tip = QLabel("拖动行可调整顺序 · 双击打开源文件 · 右键更多操作")
        tip.setObjectName("Hint")
        bottom.addWidget(tip)
        bottom.addStretch(1)

        self.btn_up = QPushButton("上移")
        self.btn_down = QPushButton("下移")
        self.btn_remove = QPushButton("移除")
        self.btn_clear = QPushButton("清空")
        for b in (self.btn_up, self.btn_down, self.btn_remove, self.btn_clear):
            b.setObjectName("Ghost")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            bottom.addWidget(b)
        lay.addLayout(bottom)

        # 事件绑定
        self.btn_add.clicked.connect(self.pick_files)
        self.btn_add_dir.clicked.connect(self.pick_folder)
        self.drop_hint.btn_file.clicked.connect(self.pick_files)
        self.drop_hint.btn_dir.clicked.connect(self.pick_folder)
        self.btn_sort.clicked.connect(self.sort_natural)
        self.btn_up.clicked.connect(lambda: self.move_selected(-1))
        self.btn_down.clicked.connect(lambda: self.move_selected(1))
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear_all)
        self.list.orderChanged.connect(self._on_rows_moved)
        self.list.itemDoubleClicked.connect(self._open_item)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._show_menu)
        self.list.itemSelectionChanged.connect(self._refresh_ui_state)
        return card

    def _build_settings_card(self) -> QWidget:
        card = Card()
        card.setFixedWidth(352)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)

        title = QLabel("输出设置")
        title.setObjectName("CardTitle")
        lay.addWidget(title)

        lab = QLabel("压缩档位")
        lab.setObjectName("FieldLabel")
        lay.addWidget(lab)

        self.seg = Segmented([(k, MODES[k].label) for k in ("extreme", "balanced", "high")], "balanced")
        lay.addWidget(self.seg)

        self.mode_hint = QLabel(MODES["balanced"].hint)
        self.mode_hint.setWordWrap(True)
        self.mode_hint.setObjectName("Hint")
        lay.addWidget(self.mode_hint)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: #212A34;")
        lay.addWidget(line)

        lab2 = QLabel("输出文件名")
        lab2.setObjectName("FieldLabel")
        lay.addWidget(lab2)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("合并输出")
        self.name_edit.setAcceptDrops(False)
        lay.addWidget(self.name_edit)

        lab3 = QLabel("保存到")
        lab3.setObjectName("FieldLabel")
        lay.addWidget(lab3)
        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("默认为第一个文件所在目录")
        self.dir_edit.setAcceptDrops(False)
        dir_row.addWidget(self.dir_edit, 1)
        self.btn_browse = QPushButton("浏览")
        self.btn_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_browse.setFixedWidth(56)
        dir_row.addWidget(self.btn_browse)
        lay.addLayout(dir_row)

        lay.addSpacing(2)
        self.sw_subset = Switch("字体子集化（保留可搜索文字）", True)
        self.sw_bookmarks = Switch("为每份文件生成书签目录", True)
        self.sw_open = Switch("完成后打开所在文件夹", True)
        lay.addWidget(self.sw_subset)
        lay.addWidget(self.sw_bookmarks)
        lay.addWidget(self.sw_open)

        lay.addStretch(1)

        note = QLabel("矢量布局与文字层完整保留，仅对图片做智能重采样。")
        note.setWordWrap(True)
        note.setObjectName("Hint")
        lay.addWidget(note)

        self.seg.changed.connect(self._on_mode_changed)
        self.btn_browse.clicked.connect(self.pick_output_dir)
        self.name_edit.textEdited.connect(lambda _: setattr(self, "manual_output", True))
        self.dir_edit.textEdited.connect(lambda _: setattr(self, "manual_output", True))
        return card

    def _build_bottom_card(self) -> QWidget:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 13, 16, 13)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(0)
        self.stat_origin = self._stat_block(top, "原始总量", "—")
        self._vline(top)
        self.stat_out = self._stat_block(top, "输出大小", "—")
        self._vline(top)
        self.stat_ratio = self._stat_block(top, "压缩率", "—")
        self._vline(top)
        self.stat_time = self._stat_block(top, "耗时", "—")
        top.addStretch(1)

        self.status = QLabel("添加 PDF 后即可开始")
        self.status.setObjectName("Status")
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        top.addWidget(self.status, 0, Qt.AlignmentFlag.AlignBottom)
        lay.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.progress = ProgressLine()
        row.addWidget(self.progress, 1)
        self.btn_open = QPushButton("打开文件夹")
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.setVisible(False)
        row.addWidget(self.btn_open)
        self.btn_start = QPushButton("开始合并压缩")
        self.btn_start.setObjectName("Primary")
        self.btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_start.setFixedSize(190, 42)
        row.addWidget(self.btn_start)
        lay.addLayout(row)

        self.btn_start.clicked.connect(self.on_start_clicked)
        self.btn_open.clicked.connect(self._open_output_folder)
        return card

    @staticmethod
    def _stat_block(layout: QHBoxLayout, label: str, value: str) -> QLabel:
        box = QVBoxLayout()
        box.setSpacing(0)
        l = QLabel(label)
        l.setObjectName("StatLabel")
        v = QLabel(value)
        v.setObjectName("StatValue")
        box.addWidget(l)
        box.addWidget(v)
        holder = QWidget()
        holder.setLayout(box)
        holder.setMinimumWidth(104)
        layout.addWidget(holder)
        return v

    @staticmethod
    def _vline(layout: QHBoxLayout):
        line = QFrame()
        line.setFixedSize(1, 30)
        line.setStyleSheet("background: #212A34;")
        layout.addSpacing(12)
        layout.addWidget(line)
        layout.addSpacing(12)

    # ------------------------------------------------------------ 视觉
    def _render_logo(self, size: int) -> QPixmap:
        pm = QPixmap(size * 2, size * 2)
        pm.setDevicePixelRatio(2.0)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        grad = QLinearGradient(0, 0, size, size)
        grad.setColorAt(0.0, QColor("#3D7BF5"))
        grad.setColorAt(1.0, QColor("#1B3E8F"))
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)
        p.fillPath(path, grad)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 60))
        back = QPainterPath()
        back.addRoundedRect(QRectF(size * 0.34, size * 0.24, size * 0.34, size * 0.44), 3, 3)
        p.drawPath(back)

        p.setBrush(QColor("#FFFFFF"))
        front = QPainterPath()
        front.addRoundedRect(QRectF(size * 0.27, size * 0.32, size * 0.40, size * 0.48), 3, 3)
        p.drawPath(front)

        p.setPen(QPen(QColor("#2F6BEA"), max(1.4, size * 0.055)))
        p.drawLine(int(size * 0.34), int(size * 0.46), int(size * 0.60), int(size * 0.46))
        p.drawLine(int(size * 0.34), int(size * 0.56), int(size * 0.56), int(size * 0.56))
        p.drawLine(int(size * 0.34), int(size * 0.66), int(size * 0.48), int(size * 0.66))
        p.end()
        return pm

    def _apply_dark_titlebar(self):
        if sys.platform != "win32":
            return
        try:
            import ctypes

            hwnd = int(self.winId())
            value = ctypes.c_int(1)
            for attr in (20, 19):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), 4)
        except Exception:
            pass

    # ------------------------------------------------------------ 状态
    def _refresh_ui_state(self):
        n = len(self.infos)
        pages = sum(i.pages for i in self.infos)
        size = sum(i.size for i in self.infos)
        self.count_pill.setText(f"{n} 份" if n else "0 份")
        self.stack.setCurrentWidget(self.list if n else self.drop_hint)

        sel = self.list.selectedItems()
        running = self.worker is not None and self.worker.isRunning()
        if not running:
            self.btn_start.setEnabled(n > 0)
            self.btn_start.setText("开始合并压缩")
            self.btn_start.setObjectName("Primary")
            self.btn_start.setStyleSheet("")
        self.btn_up.setEnabled(len(sel) == 1 and not running)
        self.btn_down.setEnabled(len(sel) == 1 and not running)
        self.btn_remove.setEnabled(bool(sel) and not running)
        self.btn_clear.setEnabled(n > 0 and not running)
        self.btn_sort.setEnabled(n > 1 and not running)
        self.btn_add.setEnabled(not running)
        self.btn_add_dir.setEnabled(not running)

        if not running and not self.status_override:
            if n:
                self.status.setText(f"共 {n} 份 · {pages} 页 · {format_size(size)}")
            else:
                self.status.setText("添加 PDF 后即可开始")

    def _suggest_output(self):
        if self.manual_output or not self.infos:
            return
        first = self.infos[0]
        stem = os.path.splitext(first.name)[0]
        suffix = "_合并" if len(self.infos) > 1 else "_压缩"
        self.name_edit.setText(f"{stem}{suffix}")
        self.dir_edit.setText(first.folder)
        self.dir_edit.setCursorPosition(0)
        self.dir_edit.setToolTip(first.folder)

    # ------------------------------------------------------------ 导入
    def pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择 PDF 文件", "", "PDF 文件 (*.pdf)")
        if files:
            self.add_paths(files)

    def pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择包含 PDF 的文件夹")
        if folder:
            self.add_paths([folder])

    def add_paths(self, paths):
        if self.worker and self.worker.isRunning():
            return
        self.status_override = ""
        found = collect_pdfs(paths)
        existing = {os.path.normcase(os.path.abspath(i.path)) for i in self.infos}
        new_paths = [p for p in found if os.path.normcase(os.path.abspath(p)) not in existing]
        if not new_paths:
            if found:
                self.status.setText("这些文件已在列表中")
            else:
                self.status.setText("没有找到 PDF 文件")
            return
        if self.scanner and self.scanner.isRunning():
            self.scanner.stop()
        self.status.setText(f"正在读取 {len(new_paths)} 个文件…")
        self.scanner = ScanWorker(new_paths, self)
        self.scanner.scanned.connect(self._on_scanned)
        self.scanner.finishedAll.connect(self._on_scan_done)
        self.scanner.start()

    def _on_scanned(self, info: PdfInfo):
        self.infos.append(info)

    def _on_scan_done(self, _count: int):
        if not self.user_reordered:
            self.infos.sort(key=lambda i: natural_key(i.path))
        self._rebuild()
        self._suggest_output()
        self._refresh_ui_state()

    def _rebuild(self):
        selected_paths = {i.path for i in self._selected_infos()}
        folders = {i.folder for i in self.infos}
        self.list.itemDelegate().shared_dir = folders.pop() if len(folders) == 1 else ""
        self.list.blockSignals(True)
        self.list.clear()
        for info in self.infos:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, info)
            item.setSizeHint(QSize(200, PdfRowDelegate.ROW_H))
            item.setToolTip(info.path if not info.error else f"{info.path}\n{info.error}")
            self.list.addItem(item)
        self.list.blockSignals(False)
        for idx in range(self.list.count()):
            if self.list.item(idx).data(Qt.ItemDataRole.UserRole).path in selected_paths:
                self.list.item(idx).setSelected(True)

    def _selected_infos(self) -> "list[PdfInfo]":
        return [i.data(Qt.ItemDataRole.UserRole) for i in self.list.selectedItems()]

    # ------------------------------------------------------------ 排序 / 调序
    def sort_natural(self):
        self.infos.sort(key=lambda i: natural_key(i.path))
        self.user_reordered = False
        self.status_override = ""
        self._rebuild()
        self.status.setText("已按文件名自然升序排列")

    def _on_rows_moved(self):
        self.infos = [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
        self.user_reordered = True
        self.status_override = ""
        self.status.setText("顺序已更新")

    def move_selected(self, delta: int):
        sel = self.list.selectedItems()
        if len(sel) != 1:
            return
        row = self.list.row(sel[0])
        target = row + delta
        if target < 0 or target >= len(self.infos):
            return
        self.infos[row], self.infos[target] = self.infos[target], self.infos[row]
        self.user_reordered = True
        self.status_override = ""
        self._rebuild()
        self.list.setCurrentRow(target)
        self._refresh_ui_state()

    def remove_selected(self):
        paths = {i.path for i in self._selected_infos()}
        if not paths:
            return
        self.infos = [i for i in self.infos if i.path not in paths]
        self.status_override = ""
        self._rebuild()
        self._refresh_ui_state()

    def clear_all(self):
        self.infos.clear()
        self.list.clear()
        self.user_reordered = False
        self.status_override = ""
        self.progress.setValue(0)
        self._rebuild()
        self._refresh_ui_state()

    # ------------------------------------------------------------ 输出设置
    def _on_mode_changed(self, key: str):
        self.mode_key = key
        self.mode_hint.setText(MODES[key].hint)

    def pick_output_dir(self):
        start = self.dir_edit.text() or (self.infos[0].folder if self.infos else "")
        folder = QFileDialog.getExistingDirectory(self, "选择保存位置", start)
        if folder:
            self.dir_edit.setText(folder)
            self.manual_output = True

    # ------------------------------------------------------------ 处理
    def _resolve_output(self) -> str:
        name = self.name_edit.text().strip()
        if not name:
            name = "合并输出"
        if name.lower().endswith(".pdf"):
            name = name[:-4]
        folder = self.dir_edit.text().strip()
        if not folder:
            folder = self.infos[0].folder if self.infos else os.getcwd()
        if not os.path.isdir(folder):
            try:
                os.makedirs(folder, exist_ok=True)
            except OSError as exc:
                raise ValueError(f"无法创建输出目录：{exc}") from exc
        return unique_output_path(folder, name)

    def on_start_clicked(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.status.setText("正在取消…")
            self.btn_start.setEnabled(False)
            return

        if not self.infos:
            return
        try:
            out_path = self._resolve_output()
        except ValueError as exc:
            QMessageBox.warning(self, "输出路径有误", str(exc))
            return

        self.last_result = None
        self.status_override = ""
        self.btn_open.setVisible(False)
        self.progress.setValue(0)
        for w in (self.stat_out, self.stat_ratio, self.stat_time):
            w.setText("—")
        self.stat_origin.setText(format_size(sum(i.size for i in self.infos)))

        self.worker = ConvertWorker(
            [i.path for i in self.infos],
            out_path,
            self.mode_key,
            self.sw_subset.isChecked(),
            self.sw_bookmarks.isChecked(),
            self,
        )
        self.worker.tick.connect(self._on_tick)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()
        self._creep_cap = 0
        self._creep.start()

        self.btn_start.setText("取消处理")
        self.btn_start.setObjectName("Danger")
        self.btn_start.setStyleSheet("")
        self.btn_start.setEnabled(True)
        self.btn_add.setEnabled(False)
        self.btn_add_dir.setEnabled(False)
        self.list.setDragEnabled(False)
        for b in (self.btn_up, self.btn_down, self.btn_remove, self.btn_clear, self.btn_sort):
            b.setEnabled(False)

    STAGE_CAP = {
        "合并文件": 33,
        "优化矢量数据": 42,
        "优化图片": 64,
        "字体子集化": 68,
        "清理冗余资源": 73,
        "写入输出文件": 96,
        "校验结果": 100,
        "完成": 100,
    }

    def _on_tick(self, pct: int, stage: str, detail: str):
        self.progress.setValue(max(pct, self.progress._value))
        self._creep_cap = self.STAGE_CAP.get(stage, pct)
        text = stage if not detail else f"{stage} · {detail}"
        self.status.setText(text)

    def _creep_progress(self):
        if not (self.worker and self.worker.isRunning()):
            self._creep.stop()
            return
        cur = self.progress._value
        if cur < self._creep_cap:
            self.progress.setValue(cur + max(0.12, (self._creep_cap - cur) * 0.035))

    def _on_done(self, result):
        self.last_result = result
        self._creep.stop()
        self.progress.setValue(100)
        self.stat_out.setText(format_size(result.out_bytes))
        self.stat_ratio.setText(f"{result.ratio:.1f}%")
        self.stat_time.setText(f"{result.elapsed:.1f}s")
        self.btn_open.setVisible(True)

        msg = (f"完成 · {result.pages} 页 · {format_size(result.in_bytes)} → "
               f"{format_size(result.out_bytes)}（-{result.ratio:.1f}%）")
        if result.ratio < 8:
            msg += "　·　内容以矢量/文字为主，已接近无损上限"
        self.status.setText(msg)
        self.status.setToolTip(
            f"矢量流优化 {result.vector_streams} 个 · 图片优化 {result.images_optimized} 张"
            f"（保护小图 {result.images_protected} 张）"
        )
        self.status_override = msg

        if result.warnings:
            QMessageBox.information(self, "处理完成（含提示）", "已完成，但有以下提示：\n\n" + "\n".join(result.warnings))
        if result.skipped:
            QMessageBox.information(self, "部分文件被跳过", "\n".join(result.skipped))

        if self.sw_open.isChecked() and result.output_path:
            self._open_output_folder()

    def _on_failed(self, message: str):
        self._creep.stop()
        if message == "__cancelled__":
            self.status.setText("已取消，未生成输出文件")
            self.progress.setValue(0)
            self.status_override = ""
            return
        self.status.setText("处理失败")
        self.status_override = "处理失败"
        self.progress.setValue(0)
        QMessageBox.critical(self, "处理失败", message)

    def _on_worker_finished(self):
        self.list.setDragEnabled(True)
        self.btn_start.setObjectName("Primary")
        self.btn_start.setStyleSheet("")
        self.btn_start.setEnabled(bool(self.infos))
        self.btn_start.setText("开始合并压缩")
        self.btn_add.setEnabled(True)
        self.btn_add_dir.setEnabled(True)
        self._refresh_ui_state()

    def _open_output_folder(self):
        path = self.last_result.output_path if self.last_result else ""
        if path and os.path.exists(path):
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        elif self.dir_edit.text() and os.path.isdir(self.dir_edit.text()):
            os.startfile(self.dir_edit.text())  # noqa: S606

    # ------------------------------------------------------------ 列表交互
    def _open_item(self, item):
        info = item.data(Qt.ItemDataRole.UserRole)
        if info and os.path.exists(info.path):
            os.startfile(info.path)  # noqa: S606

    def _show_menu(self, pos):
        item = self.list.itemAt(pos)
        if not item:
            return
        info = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        act_open = menu.addAction("打开源文件")
        act_reveal = menu.addAction("在文件夹中显示")
        menu.addSeparator()
        act_up = menu.addAction("上移")
        act_down = menu.addAction("下移")
        menu.addSeparator()
        act_del = menu.addAction("从列表移除")
        act = menu.exec(self.list.viewport().mapToGlobal(pos))
        if act == act_open:
            self._open_item(item)
        elif act == act_reveal:
            subprocess.Popen(f'explorer /select,"{os.path.normpath(info.path)}"')
        elif act == act_up:
            self.list.clearSelection()
            item.setSelected(True)
            self.move_selected(-1)
        elif act == act_down:
            self.list.clearSelection()
            item.setSelected(True)
            self.move_selected(1)
        elif act == act_del:
            self.list.clearSelection()
            item.setSelected(True)
            self.remove_selected()

    # ------------------------------------------------------------ 拖放
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and self._accept_urls(event.mimeData().urls()):
            event.acceptProposedAction()
            self.overlay.setGeometry(self.centralWidget().rect())
            self.overlay.show()
            self.overlay.raise_()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event):
        self.overlay.hide()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.overlay.hide()
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.add_paths(paths)
        else:
            super().dropEvent(event)

    @staticmethod
    def _accept_urls(urls) -> bool:
        for u in urls:
            if not u.isLocalFile():
                continue
            path = u.toLocalFile()
            if os.path.isdir(path) or path.lower().endswith(".pdf"):
                return True
        return False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "overlay"):
            self.overlay.setGeometry(self.centralWidget().rect())

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        if self.scanner and self.scanner.isRunning():
            self.scanner.stop()
        super().closeEvent(event)


class DropOverlay(QWidget):
    """拖拽悬停时的提示层。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor(12, 17, 24, 190))
        r = QRectF(self.rect()).adjusted(40, 40, -40, -40)
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.fillPath(path, QColor(30, 51, 82, 235))
        pen = QPen(QColor("#4C8DFF"), 2, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawPath(path)
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(20)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#E3EFFF"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "松手即可导入 PDF")
        p.end()
