"""按今日 / 本周 / 本月把会话剪进时间窗。跨天的会话按重叠秒数拆开。"""

from datetime import datetime, timedelta

from timekanban.categories import CATEGORY_META, CATEGORY_ORDER, resolve_category
from timekanban.db import get_settings, load_overrides

WEEKDAY_LABELS = "一二三四五六日"

COLLECTION = {
    "method": "poll_frontmost_app",
    "websites_collected": False,
    "note": (
        "只记录 macOS 当前最前面的 App，按采样间隔累计时长。"
        "不采集网站，不记录后台应用。"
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
    rows = list(conn.execute("SELECT * FROM sessions"))

    current = _accumulate(rows, overrides, settings, window["cur_start"], window["cur_end"])
    previous = _accumulate(rows, overrides, settings, window["prev_start"], window["prev_end"])
    ranking = sorted(current["ranking"].values(), key=lambda item: (-item["seconds"], item["display_name"]))
    demo_data = (
        conn.execute("SELECT 1 FROM sessions WHERE origin = 'demo' LIMIT 1").fetchone() is not None
    )
    return {
        "view": view,
        "date_label": f"{moment.month}月{moment.day}日 星期{WEEKDAY_LABELS[moment.weekday()]}",
        "range_label": window["range_label"],
        "source_label": "数据来自本机",
        "demo_data": demo_data,
        "total_seconds": current["total"],
        "categories": [
            {
                "key": key,
                "label": CATEGORY_META[key]["label"],
                "color": CATEGORY_META[key]["color"],
                "seconds": current["categories"][key],
            }
            for key in CATEGORY_ORDER
        ],
        "ranking": ranking,
        "comparison": {
            "label": window["label"],
            "previous_label": window["previous_label"],
            "current_seconds": current["total"],
            "previous_seconds": previous["total"],
            "delta_seconds": current["total"] - previous["total"],
        },
        "trend": _trend(rows, overrides, settings, window, moment),
        "entertainment": _entertainment(current, previous),
        "collection": COLLECTION,
        "anonymous_mode": settings["anonymous_mode"],
    }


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


def _accumulate(rows, overrides, settings, win_start, win_end):
    categories = {key: 0 for key in CATEGORY_ORDER}
    ranking = {}
    total = 0
    for row in rows:
        seconds = _overlap(row, win_start, win_end)
        if seconds <= 0:
            continue
        total += seconds
        category = resolve_category(row["app_name"], overrides.get((row["app_name"], row["kind"])))
        categories[category] += seconds
        if row["kind"] == "site" and settings["anonymous_mode"]:
            rank_key = ("site-anon", category)
            display_name = f"网站 · {CATEGORY_META[category]['label']}"
            kind = "site"
        else:
            rank_key = (row["kind"], row["app_name"])
            display_name = row["app_name"]
            kind = row["kind"]
        slot = ranking.get(rank_key)
        if slot is None:
            ranking[rank_key] = {
                "display_name": display_name,
                "kind": kind,
                "category": category,
                "color": CATEGORY_META[category]["color"],
                "seconds": seconds,
            }
        else:
            slot["seconds"] += seconds
    return {"total": total, "categories": categories, "ranking": ranking}


def _trend(rows, overrides, settings, window, now):
    points = []
    day = window["trend_start"]
    today = now.date()
    tz = now.tzinfo
    while day <= today:
        start = _day_start(day, tz)
        end = now if day == today else start + timedelta(days=1)
        piled = _accumulate(rows, overrides, settings, start, end)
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
