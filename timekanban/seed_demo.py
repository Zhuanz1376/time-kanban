"""写入标明来源的演示数据，方便没有 Mac 采集器时查看看板。"""

import argparse
from datetime import datetime, timedelta

from timekanban.db import connect, default_db_path


def seed(conn, now):
    conn.execute("DELETE FROM sessions WHERE origin = 'demo'")
    moment = now if now.tzinfo is not None else now.replace(tzinfo=datetime.now().astimezone().tzinfo)
    today = moment.date()
    tz = moment.tzinfo
    for offset in range(40):
        day = today - timedelta(days=offset)
        window_start = datetime(day.year, day.month, day.day, tzinfo=tz)
        window_end = moment if offset == 0 else window_start + timedelta(days=1)
        if day.weekday() >= 5:
            items = (("Music", 5), ("Books", 3), ("Cursor", 2))
        elif offset == 0:
            items = (("Cursor", 4), ("Music", 3), ("Books", 2), ("Terminal", 2), ("Finder", 1))
        elif offset == 1:
            items = (("Cursor", 5), ("Terminal", 3), ("Books", 2), ("Music", 1))
        else:
            items = (("Cursor", 4), ("Terminal", 2), ("Books", 2), ("Music", 2), ("Finder", 1))
        _spread(conn, window_start, window_end, items)
    conn.commit()


def _spread(conn, start, end, items):
    span = (end - start).total_seconds()
    if span < 2 or not items:
        return
    budget = min(span * 0.55, 4 * 3600)
    weight = sum(item[1] for item in items)
    step = span / len(items)
    for index, (name, share) in enumerate(items):
        slot_start = start + timedelta(seconds=step * index)
        if slot_start >= end:
            break
        duration = max(1, int(budget * share / weight))
        slot_end = min(slot_start + timedelta(seconds=duration), end)
        actual = int((slot_end - slot_start).total_seconds())
        if actual > 0:
            _insert(conn, name, slot_start, slot_end, actual)


def clear(conn):
    conn.execute("DELETE FROM sessions WHERE origin = 'demo'")
    conn.commit()


def _insert(conn, name, start, end, seconds):
    conn.execute(
        """
        INSERT INTO sessions (
          app_name, bundle_id, kind, started_at, ended_at, last_seen_at,
          duration_seconds, origin
        ) VALUES (?, '', 'app', ?, ?, ?, ?, 'demo')
        """,
        (name, start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds"), end.isoformat(timespec="seconds"), seconds),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="写入或清除时间看板的本机演示数据")
    parser.add_argument("--db", default=None)
    parser.add_argument("--clear", action="store_true", help="只删除 origin=demo 的行")
    args = parser.parse_args(argv)
    path = args.db or default_db_path()
    conn = connect(path)
    if args.clear:
        clear(conn)
        print(f"已删除演示数据。采集器写下的记录还在。数据库：{path}")
        return 0
    seed(conn, datetime.now().astimezone())
    print(f"已写入演示数据。看板会标明这不是采集结果。数据库：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
