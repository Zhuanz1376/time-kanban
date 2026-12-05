"""在 macOS 上把桌面宠物浮在其他窗口前面。Linux 上只说明跑不了。"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPRITE = ROOT / "assets" / "pet-robot.png"
SOURCE = ROOT / "pet.swift"


def main(argv=None):
    if sys.platform != "darwin":
        print(
            "桌面宠物只能在 macOS 上浮在其他窗口前面。"
            f"当前系统是 {sys.platform}。看板仍然可以在浏览器里打开。",
            file=sys.stderr,
        )
        return 2
    if not SPRITE.is_file() or not SOURCE.is_file():
        print("缺少宠物图片或程序。", file=sys.stderr)
        return 1
    cache = Path.home() / ".cache" / "timekanban"
    cache.mkdir(parents=True, exist_ok=True)
    binary = cache / "pet"
    if not binary.is_file() or SOURCE.stat().st_mtime > binary.stat().st_mtime:
        subprocess.run(
            ["swiftc", "-O", "-o", str(binary), str(SOURCE)],
            check=True,
        )
    base = os.environ.get("TIMEKANBAN_PET_URL", "http://127.0.0.1:8766").rstrip("/")
    os.execv(str(binary), [str(binary), str(SPRITE), base])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
