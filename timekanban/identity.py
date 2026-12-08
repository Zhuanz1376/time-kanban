"""把进程名和 bundle id 收成用户看见的那个应用。"""

import plistlib
import subprocess
import sys
from pathlib import Path

GENERIC_PROCESS_NAMES = {
    "electron",
    "electron helper",
    "python",
    "python3",
    "node",
    "java",
    "ruby",
}

# 辅助进程记到用户安装的那个产品上，而不是单独占一行。
HELPER_PARENT = {
    "com.tencent.imamacviewer": "com.tencent.imamac",
    "com.tencent.workbuddy.computeruse": "com.tencent.workbuddy.mac",
}

# Info.plist 读不到时，仍用 bundle id 把已经记下来的 Electron 行分开。
KNOWN_NAMES = {
    "com.workbuddy.workbuddy-ai": "WorkBuddy AI",
    "com.tencent.workbuddy.mac": "WorkBuddy",
    "com.tencent.imamac": "ima",
}


def parent_of(bundle_id):
    bundle = (bundle_id or "").strip()
    return HELPER_PARENT.get(bundle, bundle)


_NAME_CACHE = {}


def _plist_display_name(app_path):
    info = Path(app_path) / "Contents" / "Info.plist"
    if not info.is_file():
        return ""
    try:
        with info.open("rb") as handle:
            plist = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException):
        return ""
    name = (plist.get("CFBundleDisplayName") or plist.get("CFBundleName") or "").strip()
    if name.casefold() in GENERIC_PROCESS_NAMES:
        return ""
    return name


def lookup_installed_name(bundle_id):
    """在这台 Mac 上按 bundle id 读 .app 的显示名。读不到就返回空字符串。"""
    bundle = (bundle_id or "").strip()
    if not bundle or sys.platform != "darwin" or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.-" for ch in bundle):
        return ""
    if bundle in _NAME_CACHE:
        return _NAME_CACHE[bundle]
    found = ""
    try:
        completed = subprocess.run(
            ["mdfind", f"kMDItemCFBundleIdentifier == '{bundle}'"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        completed = None
    if completed and completed.returncode == 0:
        for line in completed.stdout.splitlines():
            path = _outer_app(line.strip())
            if not path:
                continue
            found = _plist_display_name(path)
            if found:
                break
    _NAME_CACHE[bundle] = found
    return found


def _outer_app(path):
    parts = Path(path).parts
    for index, part in enumerate(parts):
        if part.endswith(".app"):
            return str(Path(*parts[: index + 1]))
    return ""


def product_display_name(bundle_id, process_name, lookup=None):
    bundle = parent_of(bundle_id)
    finder = lookup_installed_name if lookup is None else lookup
    if finder and bundle:
        found = (finder(bundle) or "").strip()
        if found and found.casefold() not in GENERIC_PROCESS_NAMES:
            return found
    if bundle in KNOWN_NAMES:
        return KNOWN_NAMES[bundle]
    visible = (process_name or "").strip()
    if visible and visible.casefold() not in GENERIC_PROCESS_NAMES:
        return visible
    return bundle or visible or "App"
