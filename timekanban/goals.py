"""今日和明日的目标。时长目标存在本机，不在这里编造解读。"""

import re
from datetime import datetime

from timekanban.catalog import list_categories
from timekanban.categories import CATEGORY_META

# 工作、学习是要完成的目标；娱乐是上限。正好到达上限不算超标。
GOAL_SPECS = (
    {"key": "work", "kind": "target", "default_seconds": 4 * 3600},
    {"key": "study", "kind": "target", "default_seconds": 2 * 3600},
    {"key": "entertainment", "kind": "cap", "default_seconds": 1 * 3600},
)
GOAL_KEYS = {item["key"]: item for item in GOAL_SPECS}
MAX_SECONDS = 12 * 3600
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def list_goals(conn, day, actuals=None):
    actuals = actuals or {}
    saved = _saved(conn, day)
    labels = {item["key"]: item["label"] for item in list_categories(conn)}
    items = []
    for spec in GOAL_SPECS:
        seconds = saved.get(spec["key"], spec["default_seconds"])
        actual = int(actuals.get(spec["key"], 0) or 0)
        ratio = (actual / seconds) if seconds else (1 if actual else 0)
        over = spec["kind"] == "cap" and actual > seconds
        items.append(
            {
                "key": spec["key"],
                "label": labels.get(spec["key"], CATEGORY_META[spec["key"]]["label"]),
                "kind": spec["kind"],
                "seconds": seconds,
                "actual_seconds": actual,
                "ratio": ratio,
                "over": over,
                "source": "saved" if spec["key"] in saved else "default",
            }
        )
    return items


def save_goals(conn, day, items):
    stamp = _clean_day(day)
    if not isinstance(items, list) or not items:
        raise ValueError("需要至少一项目标")
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("目标格式无效")
        key = item.get("key")
        if key not in GOAL_KEYS:
            raise ValueError("目标只能是工作、学习或娱乐")
        seconds = item.get("seconds")
        if isinstance(seconds, bool) or not isinstance(seconds, int):
            raise ValueError("时长需要整数秒")
        if seconds < 0 or seconds > MAX_SECONDS or seconds % 60:
            raise ValueError("时长需要是 0 到 12 小时之间的整分钟")
        cleaned.append((stamp, key, seconds))
    for stamp, key, seconds in cleaned:
        conn.execute(
            """
            INSERT INTO goals (day, category, seconds) VALUES (?, ?, ?)
            ON CONFLICT(day, category) DO UPDATE SET seconds = excluded.seconds
            """,
            (stamp, key, seconds),
        )
    conn.commit()
    return list_goals(conn, stamp)


def _saved(conn, day):
    stamp = _clean_day(day)
    return {
        row["category"]: row["seconds"]
        for row in conn.execute("SELECT category, seconds FROM goals WHERE day = ?", (stamp,))
    }


def _clean_day(day):
    stamp = (day or "").strip()
    if not DAY_RE.match(stamp):
        raise ValueError("日期无效")
    try:
        datetime.strptime(stamp, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("日期无效") from exc
    return stamp
