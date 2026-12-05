"""分类目录。四个目标和「未知」不能删；其余分类存在本机。"""

import re
import secrets

from timekanban.categories import CATEGORY_META, CATEGORY_ORDER

LOCKED_KEYS = (*CATEGORY_ORDER, "unknown")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def list_categories(conn):
    stored = {
        row["key"]: row
        for row in conn.execute("SELECT key, label, color, position FROM categories")
    }
    items = [_merge(key, stored.get(key)) for key in CATEGORY_ORDER]
    customs = [row for key, row in stored.items() if key not in LOCKED_KEYS]
    customs.sort(key=lambda row: (row["position"], row["key"]))
    for row in customs:
        items.append(
            {
                "key": row["key"],
                "label": row["label"],
                "color": row["color"].lower(),
                "builtin": False,
                "deletable": True,
            }
        )
    items.append(_merge("unknown", stored.get("unknown")))
    return items


def known_keys(conn):
    return {item["key"] for item in list_categories(conn)}


def create_category(conn, label, color):
    cleaned = _clean_label(label)
    paint = _clean_color(color)
    current = list_categories(conn)
    _ensure_unique(current, cleaned, None)
    key = "c" + secrets.token_hex(4)
    position = 1 + conn.execute("SELECT COALESCE(MAX(position), 0) FROM categories").fetchone()[0]
    conn.execute(
        "INSERT INTO categories (key, label, color, position) VALUES (?, ?, ?, ?)",
        (key, cleaned, paint, position),
    )
    conn.commit()
    return _one(conn, key)


def update_category(conn, key, label, color):
    name = (key or "").strip()
    cleaned = _clean_label(label)
    paint = _clean_color(color)
    current = list_categories(conn)
    if not any(item["key"] == name for item in current):
        raise ValueError("没有这个分类")
    _ensure_unique(current, cleaned, name)
    conn.execute(
        """
        INSERT INTO categories (key, label, color, position) VALUES (?, ?, ?, 0)
        ON CONFLICT(key) DO UPDATE SET label = excluded.label, color = excluded.color
        """,
        (name, cleaned, paint),
    )
    conn.commit()
    return _one(conn, name)


def delete_category(conn, key):
    name = (key or "").strip()
    current = list_categories(conn)
    found = next((item for item in current if item["key"] == name), None)
    if found is None:
        raise ValueError("没有这个分类")
    if not found["deletable"]:
        raise ValueError("工作、学习、娱乐、其他和未知不能删除")
    conn.execute("UPDATE overrides SET category = 'other' WHERE category = ?", (name,))
    conn.execute("DELETE FROM categories WHERE key = ?", (name,))
    conn.commit()
    return {"deleted": name, "fallback": "other", "categories": list_categories(conn)}


def _merge(key, row):
    base = CATEGORY_META[key]
    return {
        "key": key,
        "label": row["label"] if row else base["label"],
        "color": (row["color"] if row else base["color"]).lower(),
        "builtin": True,
        "deletable": False,
    }


def _one(conn, key):
    return next(item for item in list_categories(conn) if item["key"] == key)


def _clean_label(label):
    name = (label or "").strip()
    if not name or len(name) > 20 or any(char in name for char in "\r\n"):
        raise ValueError("名称无效")
    return name


def _clean_color(color):
    paint = (color or "").strip()
    if not COLOR_RE.match(paint):
        raise ValueError("颜色需要是 # 开头的六位色值")
    return paint.lower()


def _ensure_unique(items, label, ignore_key):
    folded = label.casefold()
    for item in items:
        if item["key"] != ignore_key and item["label"].casefold() == folded:
            raise ValueError("已经有这个名字")
