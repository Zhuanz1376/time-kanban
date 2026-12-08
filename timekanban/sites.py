"""浏览器前台标签的站点。没有配好模型时保持未知，不编造分类。"""

import os
from urllib.parse import urlparse

from timekanban.categories import resolve_site_category

BROWSERS = {
    "com.apple.Safari": "Safari",
    "com.google.Chrome": "Google Chrome",
    "com.google.Chrome.canary": "Google Chrome Canary",
    "com.microsoft.edgemac": "Microsoft Edge",
    "com.brave.Browser": "Brave Browser",
    "org.mozilla.firefox": "Firefox",
    "company.thebrowser.Browser": "Arc",
    "com.operasoftware.Opera": "Opera",
    "com.vivaldi.Vivaldi": "Vivaldi",
}

CHROMIUM_BUNDLES = {
    "com.google.Chrome",
    "com.google.Chrome.canary",
    "com.microsoft.edgemac",
    "com.brave.Browser",
    "com.operasoftware.Opera",
    "com.vivaldi.Vivaldi",
    "company.thebrowser.Browser",
}


def is_browser(bundle_id):
    return parent_bundle(bundle_id) in BROWSERS


def parent_bundle(bundle_id):
    return (bundle_id or "").strip()


def browser_tab_script(bundle_id):
    bundle = parent_bundle(bundle_id)
    if bundle == "com.apple.Safari":
        return (
            'tell application "Safari"\n'
            '  if (count of windows) is 0 then return ""\n'
            "  return URL of current tab of front window\n"
            "end tell"
        )
    if bundle == "org.mozilla.firefox":
        return (
            'tell application "Firefox"\n'
            '  if (count of windows) is 0 then return ""\n'
            "  return URL of current tab of front window\n"
            "end tell"
        )
    if bundle in CHROMIUM_BUNDLES:
        app_name = BROWSERS[bundle].replace('"', "")
        return (
            f'tell application "{app_name}"\n'
            '  if (count of windows) is 0 then return ""\n'
            "  return URL of active tab of front window\n"
            "end tell"
        )
    return ""


def host_of(url):
    raw = (url or "").strip()
    if not raw or raw.lower() in {"missing value", "undefined"}:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    host = (urlparse(raw).hostname or "").strip().lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def classify_site(host):
    """留给以后的模型。没有地址和密钥时返回 None，调用方继续把站点留在未知。"""
    endpoint = os.environ.get("TIMEKANBAN_SITE_MODEL_URL", "").strip()
    key = os.environ.get("TIMEKANBAN_SITE_API_KEY", "").strip()
    if not endpoint or not key or not (host or "").strip():
        return None
    return None


def category_for_site(host, override=None):
    learned = classify_site(host)
    if learned:
        return resolve_site_category(learned)
    return resolve_site_category(override)
