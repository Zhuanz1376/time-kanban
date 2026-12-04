"""macOS 采集器：轮询当前最前面的 App。不读取网址，也不记录后台应用。"""

import argparse
import subprocess
import sys
import time
from datetime import datetime

from timekanban.db import connect, default_db_path
from timekanban.recorder import Recorder

APPLESCRIPT = """
tell application "System Events"
  set frontApp to first application process whose frontmost is true
  set appName to name of frontApp
  try
    set bid to bundle identifier of frontApp
  on error
    set bid to ""
  end try
  return appName & tab & bid
end tell
"""

PERMISSION_HELP = """
macOS 权限（采不到前台应用时，按这几步检查）：

1. 打开「系统设置 → 隐私与安全性 → 辅助功能」。
2. 打开正在运行采集器的终端的开关。用「终端」、iTerm，还是 Cursor 自带终端，就打开那一个。
   这一项是为了让「系统事件」(System Events) 回答：现在最前面的是哪个 App。
3. 如果系统弹出自动化授权，允许终端控制 System Events。
4. 采集器不申请屏幕录制，也读不到窗口里的网页地址。

授权后重新运行：

    python3 -m timekanban.collector
"""


def parse_frontmost(output):
    text = (output or "").strip()
    if not text:
        raise ValueError("系统事件没有返回前台应用")
    name, _sep, bundle = text.partition("\t")
    name = name.strip()
    if not name:
        raise ValueError("前台应用名为空")
    return name, bundle.strip()


def read_frontmost():
    if sys.platform != "darwin":
        raise OSError("采集器只能在 macOS 上读取前台应用")
    completed = subprocess.run(
        ["osascript", "-e", APPLESCRIPT],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "osascript 失败").strip()
        raise RuntimeError(detail)
    return parse_frontmost(completed.stdout)


def run(argv):
    parser = argparse.ArgumentParser(description="轮询 macOS 前台 App 并写入本机 SQLite")
    parser.add_argument("--interval", type=float, default=5, help="采样间隔秒数，默认 5")
    parser.add_argument("--db", default=None)
    parser.add_argument("--once", action="store_true", help="只采样一次，便于确认权限")
    args = parser.parse_args(argv[1:])
    if args.interval <= 0:
        raise SystemExit("采样间隔必须大于 0")
    path = args.db or default_db_path()
    conn = connect(path)
    recorder = Recorder(conn, interval_seconds=args.interval)
    print(f"采集器写入 {path}", flush=True)
    print("只记录当前最前面的 App。不采集网站，不记录后台应用。", flush=True)
    print("采样间隔过长或电脑睡眠时，中间的空隙不会算进上一个 App。Ctrl+C 停止。", flush=True)
    hinted = False
    try:
        while True:
            try:
                name, bundle = read_frontmost()
                result = recorder.observe(name, bundle, now=datetime.now().astimezone())
                print(f"记录 {name}（本次会话累计 {result['duration_seconds']} 秒）", flush=True)
            except Exception as exc:
                print(f"本次采样失败：{exc}", file=sys.stderr)
                if not hinted:
                    print(PERMISSION_HELP, file=sys.stderr)
                    hinted = True
            if args.once:
                return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n已停止采集。已经写入的时长还在数据库里。")
        return 0


def cli(argv, platform=None):
    system = platform or sys.platform
    if system != "darwin":
        return 2, (
            f"时间看板采集器只能在 macOS 上读取前台应用。当前系统是 {system}。"
            "看板可以在这台电脑上打开，但这个系统没有前台应用接口。"
        )
    return run(argv), ""


def main(argv=None):
    code, message = cli(list(sys.argv if argv is None else argv))
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
