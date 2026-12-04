"""把前台应用采样写成会话。采样中断不会把空隙算进上一个 App。"""

from datetime import datetime


def max_gap_seconds(interval_seconds):
    return max(int(interval_seconds) * 3, 15)


class Recorder:
    def __init__(self, conn, interval_seconds=5):
        if interval_seconds <= 0:
            raise ValueError("采样间隔必须大于 0")
        self.conn = conn
        self.interval_seconds = interval_seconds
        self.max_gap = max_gap_seconds(interval_seconds)

    def observe(self, app_name, bundle_id="", now=None, kind="app", origin="collector"):
        name = (app_name or "").strip()
        if not name:
            raise ValueError("应用名为空")
        if kind not in {"app", "site"}:
            raise ValueError("kind 只能是 app 或 site")
        moment = now or datetime.now().astimezone()
        if moment.tzinfo is None:
            raise ValueError("采样时间需要带时区")
        latest = self.conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 1").fetchone()
        if latest and self._can_continue(latest, name, kind, origin, moment):
            started = datetime.fromisoformat(latest["started_at"])
            duration = max(0, int(round((moment - started).total_seconds())))
            stamp = moment.isoformat(timespec="seconds")
            self.conn.execute(
                """
                UPDATE sessions
                SET ended_at = ?, last_seen_at = ?, duration_seconds = ?, bundle_id = ?
                WHERE id = ?
                """,
                (stamp, stamp, duration, bundle_id or latest["bundle_id"], latest["id"]),
            )
            self.conn.commit()
            return {"app_name": name, "duration_seconds": duration, "continued": True}
        stamp = moment.isoformat(timespec="seconds")
        self.conn.execute(
            """
            INSERT INTO sessions (
              app_name, bundle_id, kind, started_at, ended_at, last_seen_at,
              duration_seconds, origin
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (name, bundle_id or "", kind, stamp, stamp, stamp, origin),
        )
        self.conn.commit()
        return {"app_name": name, "duration_seconds": 0, "continued": False}

    def _can_continue(self, row, name, kind, origin, moment):
        if row["origin"] != origin or row["app_name"] != name or row["kind"] != kind:
            return False
        gap = (moment - datetime.fromisoformat(row["last_seen_at"])).total_seconds()
        return gap <= self.max_gap
