"""打包后 exe 本机验证：自检 + 界面截图 + 正常启动留存。"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "PDF合并压缩工具.exe")
DEMO = os.path.join(ROOT, "demo")
TMP = os.path.join(tempfile.gettempdir(), "pdfmerge_verify")


def main() -> int:
    if not os.path.isfile(EXE):
        print("缺少 exe:", EXE)
        return 2
    os.makedirs(TMP, exist_ok=True)

    # 1. 自检
    report = os.path.join(TMP, "selftest.json")
    if os.path.exists(report):
        os.remove(report)
    t0 = time.time()
    proc = subprocess.run([EXE, "--selftest", report], capture_output=True)
    dt = time.time() - t0
    data = json.load(open(report, encoding="utf-8")) if os.path.exists(report) else {}
    failed = [c["name"] for c in data.get("checks", []) if not c.get("pass")]
    print(f"[1] 自检 exit={proc.returncode} 用时 {dt:.1f}s ok={data.get('ok')} 项={len(data.get('checks', []))} 失败={failed}")

    # 2. 界面截图（带文件）
    ascii_dir = os.path.join(TMP, "pdfs")
    shutil.rmtree(ascii_dir, ignore_errors=True)
    os.makedirs(ascii_dir, exist_ok=True)
    files = []
    for i, name in enumerate(sorted(os.listdir(DEMO))):
        if name.lower().endswith(".pdf"):
            dst = os.path.join(ascii_dir, f"doc_{i + 1}.pdf")
            shutil.copy2(os.path.join(DEMO, name), dst)
            files.append(dst)
    shot1 = os.path.join(TMP, "exe_ui_loaded.png")
    shot2 = os.path.join(TMP, "exe_ui_empty.png")
    for p in (shot1, shot2):
        if os.path.exists(p):
            os.remove(p)
    subprocess.run([EXE, *files, f"--shot={shot1}"], timeout=180)
    subprocess.run([EXE, f"--shot={shot2}"], timeout=180)
    print(f"[2] 截图 有文件={os.path.exists(shot1)} 空列表={os.path.exists(shot2)}")

    # 3. 正常启动（无参数）留存 3 秒，确认进程存活
    p = subprocess.Popen([EXE])
    time.sleep(6)
    alive = p.poll() is None
    p.terminate()
    print(f"[3] 正常启动存活={alive}")

    ok = data.get("ok") and not failed and os.path.exists(shot1) and os.path.exists(shot2) and alive
    print("VERIFY RESULT:", "PASS" if ok else "FAIL")
    print("截图目录:", TMP)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
