import os
import sqlite3
from pathlib import Path

from timekanban.catalog import known_keys
from timekanban.categories import default_category

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  app_name TEXT NOT NULL,
  bundle_id TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'app',
  started_at TEXT NOT NULL,
  ended_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  duration_seconds INTEGER NOT NULL,
  origin TEXT NOT NULL DEFAULT 'collector',
  host TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS overrides (
  target_key TEXT NOT NULL,
  kind TEXT NOT NULL,
  category TEXT NOT NULL,
  PRIMARY KEY (target_key, kind)
);

CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS goals (
  day TEXT NOT NULL,
  category TEXT NOT NULL,
  seconds INTEGER NOT NULL,
  PRIMARY KEY (day, category)
);

CREATE TABLE IF NOT EXISTS categories (
  key TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  color TEXT NOT NULL,
  position INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
  out_trade_no TEXT PRIMARY KEY,
  day TEXT NOT NULL,
  total_amount TEXT NOT NULL,
  subject TEXT NOT NULL,
  status TEXT NOT NULL,
  trade_no TEXT NOT NULL DEFAULT '',
  trade_status TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  paid_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS pay_notifies (
  notify_id TEXT PRIMARY KEY,
  out_trade_no TEXT NOT NULL,
  trade_no TEXT NOT NULL DEFAULT '',
  trade_status TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
  day TEXT PRIMARY KEY,
  body TEXT NOT NULL,
  anonymous_mode INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refunds (
  out_request_no TEXT PRIMARY KEY,
  out_trade_no TEXT NOT NULL,
  refund_amount TEXT NOT NULL,
  status TEXT NOT NULL
);
"""


def default_db_path():
    configured = os.environ.get("TIMEKANBAN_DB")
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parent.parent / "data" / "timekanban.sqlite"


def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.executescript(SCHEMA)
    _ensure_session_columns(conn)
    return conn


def _ensure_session_columns(conn):
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "host" not in cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN host TEXT NOT NULL DEFAULT ''")


def get_settings(conn):
    rows = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM settings")}
    return {
        "anonymous_mode": rows.get("anonymous_mode", "1") == "1",
        "cross_device_consent": rows.get("cross_device_consent", "0") == "1",
        "uploads_enabled": False,
        "storage": "local",
    }


def save_settings(conn, anonymous_mode, cross_device_consent):
    pairs = (
        ("anonymous_mode", "1" if anonymous_mode else "0"),
        ("cross_device_consent", "1" if cross_device_consent else "0"),
    )
    for key, value in pairs:
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
    conn.commit()
    return get_settings(conn)


def load_overrides(conn):
    return {
        (row["target_key"], row["kind"]): row["category"]
        for row in conn.execute("SELECT target_key, kind, category FROM overrides")
    }


def describe_target(conn, target_key, kind):
    override = load_overrides(conn).get((target_key, kind))
    if override:
        return {
            "target_key": target_key,
            "kind": kind,
            "category": override,
            "source": "override",
        }
    return {
        "target_key": target_key,
        "kind": kind,
        "category": default_category(target_key),
        "source": "default",
    }


def list_targets(conn):
    seen = []
    known = set()
    for row in conn.execute("SELECT DISTINCT app_name, kind FROM sessions ORDER BY kind, app_name"):
        key = (row["app_name"], row["kind"])
        seen.append(key)
        known.add(key)
    for key in sorted(load_overrides(conn)):
        if key not in known:
            seen.append(key)
    return [describe_target(conn, name, kind) for name, kind in seen]


def _clean_target(conn, target_key, kind, category):
    name = (target_key or "").strip()
    if kind not in {"app", "site"}:
        raise ValueError("kind 只能是 app 或 site")
    if category not in known_keys(conn):
        raise ValueError("没有这个分类")
    if not name or len(name) > 200 or any(char in name for char in "\r\n"):
        raise ValueError("名称无效")
    return name


def upsert_override(conn, target_key, kind, category):
    name = _clean_target(conn, target_key, kind, category)
    conn.execute(
        """
        INSERT INTO overrides (target_key, kind, category) VALUES (?, ?, ?)
        ON CONFLICT(target_key, kind) DO UPDATE SET category = excluded.category
        """,
        (name, kind, category),
    )
    conn.commit()
    return describe_target(conn, name, kind)


def delete_override(conn, target_key, kind):
    name = (target_key or "").strip()
    if kind not in {"app", "site"} or not name:
        raise ValueError("无法识别要恢复的项目")
    conn.execute("DELETE FROM overrides WHERE target_key = ? AND kind = ?", (name, kind))
    conn.commit()
    return describe_target(conn, name, kind)
