"""按今日 / 本周 / 本月把会话剪进时间窗。跨天的会话按重叠秒数拆开。"""

from datetime import datetime, timedelta

from timekanban.catalog import list_categories
from timekanban.categories import CATEGORY_META, CATEGORY_ORDER, resolve_category, resolve_site_category
from timekanban.db import get_settings, load_overrides
from timekanban.ai_review import build_review
from timekanban.goals import list_goals
from timekanban.identity import parent_of, product_display_name

WEEKDAY_LABELS = "一二三四五六日"

COLLECTION = {
    "method": "poll_frontmost_app",
    "websites_collected": True,
    "note": (
        "只记录 macOS 当前最前面的 App，按采样间隔累计时长。"
        "浏览器在最前面时，会记下当前标签的域名；不记录后台应用。"
        "睡眠、锁屏或采集器停掉造成的采样空隙，不会算进上一个 App。"
    ),
}


def aggregate(conn, view, now):
    if view not in {"today", "week", "month"}:
        raise ValueError("view 只能是 today、week 或 month")
    moment = _as_local(now)
    window = _windows(view, moment)
    settings = get_settings(conn)
    overrides = load_overrides(conn)
    catalog = list_categories(conn)
    rows = list(conn.execute("SELECT * FROM sessions"))

    current = _accumulate(rows, overrides, settings, window["cur_start"], window["cur_end"], catalog)
    previous = _accumulate(rows, overrides, settings, window["prev_start"], window["prev_end"], catalog)
    ranking = sorted(current["ranking"].values(), key=lambda item: (-item["seconds"], item["display_name"]))
    demo_data = (
        conn.execute("SELECT 1 FROM sessions WHERE origin = 'demo' LIMIT 1").fetchone() is not None
    )
    payload = {
        "view": view,
        "date_label": f"{moment.month}月{moment.day}日 星期{WEEKDAY_LABELS[moment.weekday()]}",
        "range_label": window["range_label"],
        "source_label": "数据来自本机",
        "demo_data": demo_data,
        "total_seconds": current["total"],
        "categories": [
            {
                "key": key,
                "label": _meta(catalog, key)["label"],
                "color": _meta(catalog, key)["color"],
                "seconds": current["categories"].get(key, 0),
            }
            for key in _visible_categories(current["categories"], catalog)
        ],
        "ranking": ranking,
        "comparison": {
            "label": window["label"],
            "previous_label": window["previous_label"],
            "current_seconds": current["total"],
            "previous_seconds": previous["total"],
            "delta_seconds": current["total"] - previous["total"],
        },
        "trend": _trend(rows, overrides, settings, window, moment, catalog),
        "entertainment": _entertainment(current, previous),
        "collection": COLLECTION,
        "anonymous_mode": settings["anonymous_mode"],
        "date": moment.date().isoformat(),
        "tomorrow": (moment.date() + timedelta(days=1)).isoformat(),
        "goals": None,
        "review": None,
    }
    if view == "today":
        goals = list_goals(conn, payload["date"], current["categories"])
        payload["goals"] = goals
        facts = _collect_facts(rows, overrides, settings, window["cur_start"], window["cur_end"], goals, catalog)
        facts["anonymous_mode"] = settings["anonymous_mode"]
        facts["demo_data"] = demo_data
        review = build_review(conn, payload["date"], facts, now=moment)
        review["facts"] = {
            "goals": facts.get("goals") or [],
            "switches": facts.get("switches") or 0,
            "bursts": facts.get("bursts") or [],
            "sites": facts.get("sites") or [],
            "demo_data": bool(facts.get("demo_data")),
        }
        payload["review"] = review
    return payload


def _windows(view, now):
    today = now.date()
    tz = now.tzinfo
    if view == "today":
        cur_start = _day_start(today, tz)
        trend_start = today
        label = "今日 vs 昨日"
        previous_label = "昨日同期"
        range_label = f"{today.month}月{today.day}日"
        prev_start = cur_start - timedelta(days=1)
    elif view == "week":
        monday = today - timedelta(days=today.weekday())
        cur_start = _day_start(monday, tz)
        trend_start = monday
        label = "本周 vs 上周"
        previous_label = "上周同期"
        range_label = f"{monday.month}月{monday.day}日 – {today.month}月{today.day}日"
        prev_start = cur_start - timedelta(days=7)
    else:
        month_start = today.replace(day=1)
        cur_start = _day_start(month_start, tz)
        trend_start = month_start
        label = "本月 vs 上月"
        previous_label = "上月同期"
        range_label = f"{today.year}年{today.month}月"
        prev_month = _shift_month(month_start, -1)
        prev_start = _day_start(prev_month, tz)
    elapsed = now - cur_start
    prev_end = prev_start + elapsed
    if prev_end > cur_start:
        prev_end = cur_start
    return {
        "cur_start": cur_start,
        "cur_end": now,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "label": label,
        "previous_label": previous_label,
        "range_label": range_label,
        "trend_start": trend_start,
        "view": view,
    }


def _meta(catalog, key):
    for item in catalog:
        if item["key"] == key:
            return item
    return {"label": CATEGORY_META.get(key, {}).get("label", key), "color": "#7c7590"}


def _known(catalog):
    return {item["key"] for item in catalog}


def _collect_facts(rows, overrides, settings, win_start, win_end, goals, catalog):
    """给以后的模型准备的事实。匿名时不放域名。"""
    anonymous = settings["anonymous_mode"]
    known = _known(catalog)
    spans = []
    sites = {}
    for row in rows:
        seconds = _overlap(row, win_start, win_end)
        if seconds <= 0:
            continue
        host = _row_host(row)
        bundle = parent_of(row["bundle_id"])
        display = product_display_name(row["bundle_id"], row["app_name"])
        if host and anonymous and display.casefold() == host.casefold():
            display = "网站"
        if host:
            category = resolve_site_category(overrides.get((host, "site")), known)
        else:
            category = resolve_category(row["app_name"], overrides.get((row["app_name"], "app")), known)
        started = datetime.fromisoformat(row["started_at"])
        spans.append(
            {
                "started": started,
                "identity": bundle or display,
                "name": display,
                "category": category,
                "seconds": seconds,
            }
        )
        if host and not anonymous:
            sites[host] = sites.get(host, 0) + seconds
    spans.sort(key=lambda item: item["started"])
    switches = 0
    previous = None
    bursts = {}
    for span in spans:
        if previous and span["identity"] != previous:
            switches += 1
        previous = span["identity"]
        if span["category"] != "entertainment":
            continue
        if span["started"] < win_start or span["started"] >= win_end:
            continue
        hour = span["started"].hour
        slot = bursts.setdefault(hour, {"opens": 0, "apps": []})
        slot["opens"] += 1
        if span["name"] not in slot["apps"]:
            slot["apps"].append(span["name"])
    return {
        "goals": [
            {
                "key": item["key"],
                "kind": item["kind"],
                "seconds": item["seconds"],
                "actual_seconds": item["actual_seconds"],
                "over": item["over"],
            }
            for item in goals
        ],
        "switches": switches,
        "bursts": [
            {
                "hour": hour,
                "category": "entertainment",
                "opens": slot["opens"],
                "apps": slot["apps"],
            }
            for hour, slot in sorted(bursts.items())
        ],
        "sites": [
            {"host": host, "seconds": seconds}
            for host, seconds in sorted(sites.items(), key=lambda item: (-item[1], item[0]))
        ],
    }


def _visible_categories(totals, catalog):
    keys = [item["key"] for item in catalog if item["key"] in CATEGORY_ORDER]
    for item in catalog:
        if item["deletable"] and totals.get(item["key"], 0) > 0:
            keys.append(item["key"])
    if totals.get("unknown", 0) > 0:
        keys.append("unknown")
    return keys


def _row_host(row):
    if "host" in row.keys() and row["host"]:
        return row["host"]
    if row["kind"] == "site":
        return row["app_name"]
    return ""


def _accumulate(rows, overrides, settings, win_start, win_end, catalog):
    known = _known(catalog)
    meta = {item["key"]: item for item in catalog}
    categories = {key: 0 for key in known}
    ranking = {}
    total = 0
    for row in rows:
        seconds = _overlap(row, win_start, win_end)
        if seconds <= 0:
            continue
        total += seconds
        bundle = parent_of(row["bundle_id"])
        display_name = product_display_name(row["bundle_id"], row["app_name"])
        rank_key = ("bundle", bundle) if bundle else ("name", display_name)
        host = _row_host(row)
        if host:
            category = resolve_site_category(overrides.get((host, "site")), known)
        else:
            category = resolve_category(row["app_name"], overrides.get((row["app_name"], "app")), known)
        if category not in categories:
            category = "other"
        categories[category] += seconds
        slot = ranking.get(rank_key)
        if slot is None:
            slot = {
                "display_name": display_name,
                "bundle_id": bundle,
                "kind": "app",
                "category": category,
                "color": meta[category]["color"],
                "seconds": 0,
                "sites": {},
                "_by_category": {},
            }
            ranking[rank_key] = slot
        slot["seconds"] += seconds
        slot["_by_category"][category] = slot["_by_category"].get(category, 0) + seconds
        if host and not settings["anonymous_mode"]:
            site = slot["sites"].get(host)
            if site is None:
                slot["sites"][host] = {
                    "display_name": host,
                    "host": host,
                    "kind": "site",
                    "category": category,
                    "color": meta[category]["color"],
                    "seconds": seconds,
                }
            else:
                site["seconds"] += seconds
    for slot in ranking.values():
        dominant = max(slot["_by_category"], key=lambda key: (slot["_by_category"][key], key))
        slot["category"] = dominant
        slot["color"] = meta[dominant]["color"]
        slot["sites"] = sorted(slot["sites"].values(), key=lambda item: (-item["seconds"], item["display_name"]))
        del slot["_by_category"]
    return {"total": total, "categories": categories, "ranking": ranking}


def _trend(rows, overrides, settings, window, now, catalog):
    points = []
    day = window["trend_start"]
    today = now.date()
    tz = now.tzinfo
    while day <= today:
        start = _day_start(day, tz)
        end = now if day == today else start + timedelta(days=1)
        piled = _accumulate(rows, overrides, settings, start, end, catalog)
        if window["view"] == "week":
            label = WEEKDAY_LABELS[day.weekday()]
        else:
            label = str(day.day)
        points.append(
            {
                "date": day.isoformat(),
                "label": label,
                "seconds": piled["total"],
                "categories": piled["categories"],
            }
        )
        day += timedelta(days=1)
    return points


def _entertainment(current, previous):
    if current["total"] <= 0 or previous["total"] <= 0:
        return {"direction": "unknown", "text": "还没有足够的时长来比较娱乐占比。"}
    delta = (current["categories"]["entertainment"] / current["total"]) - (
        previous["categories"]["entertainment"] / previous["total"]
    )
    if delta > 0.02:
        return {"direction": "up", "text": "娱乐占比高于上一同期。"}
    if delta < -0.02:
        return {"direction": "down", "text": "娱乐占比低于上一同期。"}
    return {"direction": "flat", "text": "娱乐占比与上一同期接近。"}


def _overlap(row, win_start, win_end):
    start = datetime.fromisoformat(row["started_at"])
    end = datetime.fromisoformat(row["ended_at"])
    lo = max(start, win_start)
    hi = min(end, win_end)
    if hi <= lo:
        return 0
    return int((hi - lo).total_seconds())


def _as_local(now):
    # 调用方给出的时区就是「这台电脑的钟」。不要再换算到另一时区，否则跨时区机器上日期会对错。
    if now.tzinfo is None:
        return now.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return now


def _day_start(day, tz):
    return datetime(day.year, day.month, day.day, tzinfo=tz)


def _shift_month(day, months):
    index = day.year * 12 + (day.month - 1) + months
    year, month_index = divmod(index, 12)
    return day.replace(year=year, month=month_index + 1, day=1)
