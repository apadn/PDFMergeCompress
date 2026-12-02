"""打包脚本：生成免安装单文件 exe。

用法：python build.py
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
NAME = "PDF合并压缩工具"
DIST = os.path.join(ROOT, "dist")
WORK = os.path.join(ROOT, "build", "work")
SPEC = os.path.join(ROOT, "build")

EXCLUDES = [
    "tkinter",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtMultimedia",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtNetwork",
    "PySide6.QtDBus",
    "PySide6.QtSvg",
    "PySide6.QtPrintSupport",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtXml",
    "PySide6.QtConcurrent",
    "PySide6.QtUiTools",
    "PySide6.QtTest",
    "PySide6.QtSql",
    "PySide6.QtHelp",
    "PySide6.QtDesigner",
    "matplotlib",
    "numpy",
]


def main() -> int:
    print("==> 生成图标")
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_icon.py")], check=True)

    for path in (DIST, WORK):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)

    print("==> 调用 PyInstaller")
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", NAME,
        "--icon", os.path.join(ROOT, "resources", "icon.ico"),
        "--add-data", os.path.join(ROOT, "resources") + ";resources",
        "--paths", os.path.join(ROOT, "src"),
        "--distpath", DIST,
        "--workpath", WORK,
        "--specpath", SPEC,
        "--version-file", os.path.join(ROOT, "build", "version_info.txt"),
        "--log-level", "WARN",
    ]
    for mod in EXCLUDES:
        args += ["--exclude-module", mod]
    args.append(os.path.join(ROOT, "src", "main.py"))

    proc = subprocess.run(args, cwd=ROOT)
    if proc.returncode != 0:
        print("!! PyInstaller 打包失败")
        return proc.returncode

    exe = os.path.join(DIST, NAME + ".exe")
    if not os.path.isfile(exe):
        print("!! 未找到输出文件:", exe)
        return 1

    size = os.path.getsize(exe) / 1024 / 1024
    print(f"==> 完成：{exe}（{size:.1f} MB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
