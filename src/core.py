"""PDF 合并压缩引擎。

设计要点：
- 全流程本地离线处理，只读取源文件，绝不写回原文件；
- 输出先写同目录临时文件，成功后再原子替换，避免半成品；
- 压缩全程矢量保真：不栅格化页面，文字与矢量图形原样保留、可搜索可复制。
"""

from __future__ import annotations

import os
import re
import threading
import time
import unicodedata
import uuid
import zlib
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import pymupdf

try:  # 中文文件名按拼音排序（缺失时自动降级为字符序）
    from pypinyin import lazy_pinyin
except Exception:  # pragma: no cover
    lazy_pinyin = None


APP_NAME = "PDF 合并压缩"
APP_VERSION = "1.1.0"
APP_PRODUCER = "PDF Merge & Compress"

# ---------------------------------------------------------------- 压缩档位


@dataclass(frozen=True)
class Mode:
    key: str
    label: str
    desc: str
    hint: str
    dpi_threshold: int   # 仅处理高于该有效 DPI 的图片
    dpi_target: int      # 降采样到该 DPI
    quality: int         # JPEG 质量
    precision: int       # 矢量坐标保留的有效数字（0 = 不改动）


MODES: "dict[str, Mode]" = {
    "extreme": Mode(
        key="extreme",
        label="极限",
        desc="图片大幅降采样并转 JPEG，体积最小",
        hint="扫描件/手机拍照PDF 效果最明显，适合屏幕阅读与长期存档",
        dpi_threshold=120,
        dpi_target=96,
        quality=50,
        precision=4,
    ),
    "balanced": Mode(
        key="balanced",
        label="均衡",
        desc="清晰度与体积兼顾，日常分享首选",
        hint="在几乎看不出差别的前提下，通常可减少 40%–70% 体积",
        dpi_threshold=200,
        dpi_target=144,
        quality=72,
        precision=4,
    ),
    "high": Mode(
        key="high",
        label="高清",
        desc="仅轻微重采样，适合打印与高保真归档",
        hint="优先保证画质，仅清理冗余与重复资源",
        dpi_threshold=320,
        dpi_target=240,
        quality=90,
        precision=0,
    ),
}

DEFAULT_MODE = "balanced"


# ---------------------------------------------------------------- 小工具


def format_size(num: int | float) -> str:
    """把字节数格式化为易读字符串。"""
    try:
        num = float(num)
    except (TypeError, ValueError):
        return "-"
    if num < 0:
        return "-"
    units = ["B", "KB", "MB", "GB", "TB"]
    idx = 0
    while num >= 1024 and idx < len(units) - 1:
        num /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(num)} {units[idx]}"
    if num >= 100:
        return f"{num:.0f} {units[idx]}"
    if num >= 10:
        return f"{num:.1f} {units[idx]}"
    return f"{num:.2f} {units[idx]}"


_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _cjk_to_pinyin(text: str) -> str:
    if not text or lazy_pinyin is None or not _CJK_RE.search(text):
        return text
    out = []
    buf = []

    def flush():
        if buf:
            out.append("".join(lazy_pinyin("".join(buf))))
            buf.clear()

    for ch in text:
        if _CJK_RE.match(ch):
            buf.append(ch)
        else:
            flush()
            out.append(ch)
    flush()
    return "".join(out)


def natural_key(name: str):
    """自然排序键：数字按数值比较，中文按拼音，忽略大小写。"""
    base = os.path.basename(name)
    base = unicodedata.normalize("NFKC", base)
    base = _cjk_to_pinyin(base).lower()
    parts = re.split(r"(\d+)", base)
    key = []
    for part in parts:
        if part.isdigit():
            key.append((2, int(part), len(part), ""))
        elif part:
            key.append((1, 0, 0, part))
        else:
            key.append((0, 0, 0, ""))
    return key


def is_pdf(path: str) -> bool:
    return path.lower().endswith(".pdf") and os.path.isfile(path)


def collect_pdfs(paths) -> "list[str]":
    """展开文件/文件夹，返回去重后的 PDF 绝对路径列表（保持自然序）。"""
    found: "list[str]" = []
    seen = set()
    for raw in paths:
        if not raw:
            continue
        path = os.path.abspath(raw)
        if os.path.isdir(path):
            for root, dirs, files in os.walk(path):
                dirs.sort(key=natural_key)
                for fn in sorted(files, key=natural_key):
                    full = os.path.join(root, fn)
                    if is_pdf(full):
                        key = os.path.normcase(full)
                        if key not in seen:
                            seen.add(key)
                            found.append(full)
        elif is_pdf(path):
            key = os.path.normcase(path)
            if key not in seen:
                seen.add(key)
                found.append(path)
    return found


def unique_output_path(directory: str, stem: str) -> str:
    """在目录下生成不冲突的 .pdf 输出路径。"""
    safe = re.sub(r'[\\/:*?"<>|]+', "_", stem).strip() or "合并输出"
    candidate = os.path.join(directory, f"{safe}.pdf")
    idx = 2
    while os.path.exists(candidate):
        candidate = os.path.join(directory, f"{safe}_{idx}.pdf")
        idx += 1
    return candidate


# ---------------------------------------------------------------- 文件信息


@dataclass
class PdfInfo:
    path: str
    pages: int = 0
    size: int = 0
    error: str = ""
    encrypted: bool = False

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)


def inspect_pdf(path: str) -> PdfInfo:
    info = PdfInfo(path=path)
    try:
        info.size = os.path.getsize(path)
    except OSError as exc:
        info.error = f"无法读取：{exc}"
        return info
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # 损坏或非 PDF
        info.error = f"无法打开：{exc}"
        return info
    try:
        if doc.needs_pass:
            info.encrypted = True
            if not doc.authenticate(""):
                info.error = "已加密，需密码"
                return info
        info.pages = doc.page_count
        if info.pages <= 0:
            info.error = "没有页面"
    except Exception as exc:
        info.error = f"解析失败：{exc}"
    finally:
        doc.close()
    return info


# ---------------------------------------------------------------- 结果模型


class Cancelled(Exception):
    """用户取消处理。"""


@dataclass
class ProcessResult:
    output_path: str = ""
    pages: int = 0
    images: int = 0
    images_optimized: int = 0
    images_protected: int = 0
    vector_streams: int = 0
    in_bytes: int = 0
    out_bytes: int = 0
    elapsed: float = 0.0
    mode: str = DEFAULT_MODE
    text_before: int = 0
    text_after: int = 0
    warnings: "list[str]" = field(default_factory=list)
    skipped: "list[str]" = field(default_factory=list)

    @property
    def ratio(self) -> float:
        """压缩率（正数表示变小）。"""
        if self.in_bytes <= 0:
            return 0.0
        return (self.in_bytes - self.out_bytes) / self.in_bytes * 100.0

    @property
    def text_ok(self) -> bool:
        if self.text_before <= 0:
            return True
        return self.text_after >= self.text_before * 0.8


# ---------------------------------------------------------------- 内容流优化


_CSTREAM_TOKEN = re.compile(
    rb"""(?P<ws>[\x00\t\n\f\r ]+)
     |(?P<comment>%[^\r\n]*)
     |(?P<str>\((?:\\.|[^\\()])*\))
     |(?P<hex><[0-9A-Fa-f\x00\t\n\f\r ]*>)
     |(?P<dict><<|>>)
     |(?P<arr>[\[\]])
     |(?P<name>/[^\x00\t\n\f\r /\[\]<>(){}%]*)
     |(?P<num>[+-]?(?:\d+\.?\d*|\.\d+))
     |(?P<op>[A-Za-z'"*][A-Za-z0-9'"*]*)
     |(?P<other>.)""",
    re.X | re.S,
)

# 需要做坐标精度归一的算符（其余如颜色 k/K/rg/g/sc 一律不动）
_GEOM_OPS = {
    b"m", b"l", b"c", b"v", b"y", b"re", b"w", b"cm",
    b"Tm", b"Td", b"TD", b"d", b"i", b"J", b"j", b"M",
}


def _format_decimal(d: Decimal) -> bytes:
    """最短形式输出：0.50 -> .5，507.00 -> 507，-0 -> 0。"""
    if d == 0:
        return b"0"
    text = format(d.normalize(), "f")
    if text.startswith("0."):
        text = text[1:]
    elif text.startswith("-0."):
        text = "-" + text[2:]
    return text.encode()


def _round_number(raw: bytes, sig: int) -> bytes:
    try:
        value = Decimal(raw.decode())
    except (InvalidOperation, UnicodeDecodeError):
        return raw
    if value == 0:
        return b"0"
    try:
        exp = sig - 1 - value.copy_abs().adjusted()
        value = value.quantize(Decimal(1).scaleb(-exp), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return raw
    return _format_decimal(value)


def _rewrite_stream(data: bytes, sig: int) -> bytes:
    """归一化内容流里的几何坐标精度，同时合并多余空白。"""
    out: "list[bytes]" = []
    pending: "list[tuple[str, bytes]]" = []
    for match in _CSTREAM_TOKEN.finditer(data):
        kind, value = match.lastgroup, match.group(0)
        if kind in ("ws", "comment"):
            continue
        if kind == "op":
            if value == b"BI":  # 内联图像整体跳过
                id_pos = data.find(b"ID", match.end())
                ei_pos = data.find(b"EI", id_pos + 2) if id_pos >= 0 else -1
                if ei_pos > 0:
                    out.append(data[match.start():ei_pos + 2])
                    pending = []
                    continue
            if value in _GEOM_OPS and pending:
                pending = [
                    ("num", _round_number(v, sig)) if k == "num" else (k, v)
                    for k, v in pending
                ]
            for _, v in pending:
                out.append(v)
                out.append(b" ")
            pending = []
            out.append(value)
            out.append(b" ")
        else:
            pending.append((kind, value))
    for _, v in pending:
        out.append(v)
        out.append(b" ")
    return b"".join(out).strip()


def _optimize_content(doc, sig: int, cancel=None) -> int:
    """逐页归一化内容流坐标精度；仅在压缩后确实变小时才写回。"""
    if sig <= 0:
        return 0
    changed = 0
    for pno in range(doc.page_count):
        if cancel and cancel():
            raise Cancelled()
        try:
            xrefs = doc[pno].get_contents()
        except Exception:
            continue
        for xref in xrefs:
            try:
                data = doc.xref_stream(xref)
            except Exception:
                continue
            if not data or len(data) < 512:
                continue
            try:
                new = _rewrite_stream(data, sig)
                if len(new) >= len(data):
                    continue
                if len(zlib.compress(new, 6)) >= len(zlib.compress(data, 6)):
                    continue
                doc.update_stream(xref, new, compress=True)
                changed += 1
            except Exception:
                continue
    return changed


# ---------------------------------------------------------------- 图像优化

_ALLOWED_COLORSPACES = ("/DeviceRGB", "/DeviceGray", "/DeviceCMYK")
_SMALL_IMAGE_MIN_DPI = 220   # 条码 / 印章 / 小图标的最低保护分辨率


def _collect_image_usage(doc, cancel=None) -> "dict[int, list[float]]":
    """统计每个图片对象在页面上的最大显示尺寸（英寸）。"""
    usage: "dict[int, list[float]]" = {}
    for pno in range(doc.page_count):
        if cancel and cancel():
            raise Cancelled()
        try:
            infos = doc[pno].get_image_info(xrefs=True)
        except Exception:
            continue
        for info in infos:
            xref = info.get("xref", 0)
            if not xref:
                continue
            x0, y0, x1, y1 = info["bbox"]
            w_in, h_in = (x1 - x0) / 72.0, (y1 - y0) / 72.0
            if w_in <= 0.02 or h_in <= 0.02:
                continue
            slot = usage.setdefault(xref, [0.0, 0.0])
            slot[0] = max(slot[0], w_in)
            slot[1] = max(slot[1], h_in)
    return usage


def _optimize_images(doc, cfg: "Mode", cancel=None) -> "tuple[int, int, int]":
    """按显示尺寸重采样图片。

    返回 (优化数量, 保护数量, 图片总数)。

    规则：
    - 只处理 8 位、无遮罩、常规色彩空间的原图；
    - 显示面积很小的图（条码、二维码、公章、logo）保底 220 DPI，避免压成马赛克；
    - 只有重编码后确实更小时才替换。
    """
    usage = _collect_image_usage(doc, cancel)
    optimized = protected = 0
    for xref, (w_in, h_in) in usage.items():
        if cancel and cancel():
            raise Cancelled()
        try:
            keys = {
                k: doc.xref_get_key(xref, k)
                for k in ("Width", "Height", "BitsPerComponent", "ColorSpace", "Filter",
                          "SMask", "Mask", "Decode", "ImageMask")
            }
            width = int(keys["Width"][1])
            height = int(keys["Height"][1])
            bpc = int(keys["BitsPerComponent"][1])
        except Exception:
            continue
        if bpc != 8 or width < 8 or height < 8:
            continue
        if any(keys[k][0] != "null" for k in ("SMask", "Mask", "ImageMask", "Decode")):
            continue
        cs = keys["ColorSpace"][1]
        if keys["ColorSpace"][0] == "xref":
            try:
                ref = int(cs.split()[0])
                cs = doc.xref_object(ref)
            except Exception:
                continue
        if not any(tag in cs for tag in ("/DeviceRGB", "/DeviceGray", "/DeviceCMYK", "/ICCBased")):
            continue

        dpi = max(width / w_in, height / h_in)
        small = (max(w_in, h_in) < 1.6) or (w_in * h_in < 2.5)
        target = max(cfg.dpi_target, _SMALL_IMAGE_MIN_DPI) if small else cfg.dpi_target
        if small:
            protected += 1
        if dpi <= max(cfg.dpi_threshold, target * 1.02):
            continue

        new_w = max(1, int(round(w_in * target)))
        new_h = max(1, int(round(h_in * target)))
        if new_w >= width or new_h >= height:
            continue
        try:
            pix = pymupdf.Pixmap(doc, xref)
        except Exception:
            continue
        if pix.colorspace is None or pix.colorspace.n not in (1, 3, 4):
            continue
        if pix.colorspace.n == 4:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        if (pix.width, pix.height) != (new_w, new_h):
            pix = pymupdf.Pixmap(pix, new_w, new_h)
        try:
            jpeg = pix.tobytes("jpeg", jpg_quality=cfg.quality)
        except Exception:
            continue
        try:
            old_len = len(doc.xref_stream_raw(xref))
        except Exception:
            old_len = 0
        if old_len and len(jpeg) >= old_len:
            continue
        try:
            doc.update_stream(xref, jpeg, compress=False)
            doc.xref_set_key(xref, "Filter", "/DCTDecode")
            doc.xref_set_key(xref, "Width", str(new_w))
            doc.xref_set_key(xref, "Height", str(new_h))
            doc.xref_set_key(xref, "BitsPerComponent", "8")
            doc.xref_set_key(xref, "ColorSpace",
                             "/DeviceGray" if pix.colorspace.n == 1 else "/DeviceRGB")
            doc.xref_set_key(xref, "DecodeParms", "null")
            doc.xref_set_key(xref, "Decode", "null")
            optimized += 1
        except Exception:
            continue
    return optimized, protected, len(usage)


# ---------------------------------------------------------------- 核心流程


def _text_chars(doc: pymupdf.Document, max_pages: int = 30) -> int:
    """统计样本文本量，用于校验“文字仍可搜索”。"""
    total = 0
    try:
        for i in range(min(doc.page_count, max_pages)):
            total += len(doc[i].get_text("text").strip())
    except Exception:
        return 0
    return total


def merge_and_compress(
    paths,
    out_path: str,
    mode: str = DEFAULT_MODE,
    subset_fonts: bool = True,
    make_bookmarks: bool = True,
    progress=None,
    cancel=None,
) -> ProcessResult:
    """合并 + 压缩。progress(pct, stage, detail)，cancel() 返回 True 时中止。"""
    cfg = MODES.get(mode, MODES[DEFAULT_MODE])
    started = time.time()
    result = ProcessResult(mode=cfg.key)

    files = [os.path.abspath(p) for p in paths if os.path.isfile(p)]
    if not files:
        raise ValueError("没有可处理的 PDF 文件")

    out_path = os.path.abspath(out_path)
    if not out_path.lower().endswith(".pdf"):
        out_path += ".pdf"
    out_dir = os.path.dirname(out_path)
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    # 安全红线：输出路径不得覆盖任何源文件
    for src in files:
        if os.path.normcase(os.path.realpath(src)) == os.path.normcase(os.path.realpath(out_path)):
            raise ValueError("输出文件与源文件同名，请修改输出文件名")

    def report(pct: int, stage: str, detail: str = "") -> None:
        if progress:
            progress(int(max(0, min(100, pct))), stage, detail)

    def check_cancel() -> None:
        if cancel and cancel():
            raise Cancelled()

    result.in_bytes = sum(os.path.getsize(p) for p in files if os.path.exists(p))

    # ---- 1. 逐份合并（保持文字、链接、注释、矢量内容） -------------------
    doc = pymupdf.open()
    toc = []
    total = len(files)
    processed_pages = 0
    try:
        for idx, src_path in enumerate(files):
            check_cancel()
            report(1 + int(34 * idx / total), "合并文件",
                   f"{idx + 1}/{total} · {os.path.basename(src_path)}")
            try:
                src = pymupdf.open(src_path)
            except Exception as exc:
                result.skipped.append(f"{os.path.basename(src_path)}：{exc}")
                continue
            try:
                if src.needs_pass and not src.authenticate(""):
                    result.skipped.append(f"{os.path.basename(src_path)}：已加密，需要密码")
                    continue
                if src.page_count == 0:
                    result.skipped.append(f"{os.path.basename(src_path)}：没有页面")
                    continue
                if make_bookmarks:
                    toc.append([1, os.path.splitext(os.path.basename(src_path))[0],
                                processed_pages + 1])
                try:
                    for pno in range(src.page_count):
                        result.images += len(src[pno].get_images(full=False))
                except Exception:
                    pass
                doc.insert_pdf(src, links=True, annots=True)
                processed_pages = doc.page_count
            except Exception as exc:
                result.skipped.append(f"{os.path.basename(src_path)}：{exc}")
            finally:
                src.close()

        if doc.page_count == 0:
            raise ValueError("所有文件都无法读取，未生成输出")

        if make_bookmarks and len(toc) > 1:
            try:
                doc.set_toc(toc)
            except Exception:
                pass

        doc.set_metadata({
            "title": os.path.splitext(os.path.basename(out_path))[0],
            "producer": APP_PRODUCER,
            "creator": f"{APP_NAME} {APP_VERSION}",
        })

        result.text_before = _text_chars(doc)

        # ---- 2. 矢量内容精度归一化（对纯矢量 / 转曲文件收益明显） --------
        check_cancel()
        if cfg.precision:
            report(34, "优化矢量数据", f"坐标精度归一化（{cfg.precision} 位有效数字）")
            try:
                result.vector_streams = _optimize_content(doc, cfg.precision, cancel)
            except Cancelled:
                raise
            except Exception as exc:
                result.warnings.append(f"矢量优化跳过：{exc}")
        else:
            report(34, "优化矢量数据", "已跳过（高清档保留原始精度）")

        # ---- 3. 图像重采样 / 重新编码 ---------------------------------
        check_cancel()
        report(44, "优化图片",
               f"{result.images} 张图片（{cfg.label} 档 · 目标 {cfg.dpi_target} DPI）")
        try:
            optimized, protected, _total = _optimize_images(doc, cfg, cancel)
            result.images_optimized = optimized
            result.images_protected = protected
        except Cancelled:
            raise
        except Exception as exc:
            result.warnings.append(f"图片优化部分失败：{exc}")

        # ---- 4. 字体子集化 --------------------------------------------
        check_cancel()
        report(66, "字体子集化", "仅保留页面实际使用的字形")
        if subset_fonts:
            try:
                doc.subset_fonts(verbose=False)
            except Exception as exc:
                result.warnings.append(f"字体子集化跳过：{exc}")
        else:
            report(66, "字体子集化", "已跳过")

        # ---- 5. 清理冗余对象、复用重复资源、写入输出 -------------------
        check_cancel()
        tmp_name = f".{os.path.splitext(os.path.basename(out_path))[0]}.{uuid.uuid4().hex[:8]}.tmp.pdf"
        tmp_path = os.path.join(out_dir or ".", tmp_name)
        report(70, "清理冗余资源", "去重相同图片/字体，压缩对象流")

        save_kwargs = dict(
            garbage=4,          # 移除无用对象 + 合并重复对象
            clean=True,         # 清理内容流
            deflate=True,       # 对象流压缩
            deflate_images=True,
            deflate_fonts=True,
            use_objstms=1,
            linear=False,
            preserve_metadata=1,
            no_new_id=0,
        )

        holder: "dict[str, object]" = {}

        def _do_save():
            try:
                doc.save(tmp_path, **save_kwargs)
                holder["ok"] = True
            except Exception as exc:  # pragma: no cover
                holder["error"] = exc

        report(74, "写入输出文件", "正在生成 PDF…")
        th = threading.Thread(target=_do_save, daemon=True)
        th.start()
        est = max(result.in_bytes, 1)
        cancelled = False
        moved = False
        while th.is_alive():
            if cancel and cancel():
                cancelled = True
                break
            try:
                written = os.path.getsize(tmp_path)
            except OSError:
                written = 0
            fake_pct = 74 + min(20, 20 * written / est)
            report(fake_pct, "写入输出文件", f"已写入 {format_size(written)}")
            time.sleep(0.15)

        try:
            if cancelled:
                th.join()  # 等待写入线程收尾，避免临时文件残留或输出不完整
                raise Cancelled()
            th.join(timeout=1.0)
            if "error" in holder:
                raise holder["error"]
            if not os.path.exists(tmp_path):
                raise RuntimeError("写出失败：临时文件不存在")

            # ---- 5. 原子落盘 + 结果校验 -----------------------------------
            report(96, "校验结果", "检查页数与文字层")
            os.replace(tmp_path, out_path)
            moved = True
        finally:
            if not moved and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
        doc.close()

        result.output_path = out_path
        result.out_bytes = os.path.getsize(out_path)
        try:
            check = pymupdf.open(out_path)
            try:
                result.pages = check.page_count
                result.text_after = _text_chars(check)
            finally:
                check.close()
        except Exception as exc:
            result.warnings.append(f"输出校验失败：{exc}")

        if result.text_before > 0 and not result.text_ok:
            result.warnings.append("部分文字层可能受影响，建议改用「高清」档位")

        result.elapsed = time.time() - started
        report(100, "完成", f"{format_size(result.out_bytes)} · 用时 {result.elapsed:.1f}s")
        return result
    finally:
        try:
            doc.close()
        except Exception:
            pass


def verify_output(path: str, expect_pages: int = 0) -> "list[str]":
    """轻量校验：能打开、页数正确（返回问题列表，空表示通过）。"""
    issues = []
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        return [f"无法打开输出：{exc}"]
    try:
        if doc.page_count <= 0:
            issues.append("输出没有页面")
        if expect_pages and doc.page_count != expect_pages:
            issues.append(f"页数不一致：{doc.page_count} != {expect_pages}")
    finally:
        doc.close()
    return issues
