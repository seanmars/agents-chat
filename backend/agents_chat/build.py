"""指令列入口: build 前端."""
import shutil
import subprocess
import sys

from .config import FRONTEND


def main():
    pnpm = shutil.which("pnpm")  # Windows 的 pnpm 是 .cmd, 要用完整路徑才能執行
    if pnpm is None:
        sys.exit("找不到指令 pnpm。請先安裝 Node.js 和 pnpm,並重開終端機再執行")
    for step in ("install", "build"):
        code = subprocess.run([pnpm, "--dir", str(FRONTEND.parent), step]).returncode
        if code:
            sys.exit(code)
