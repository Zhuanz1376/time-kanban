"""本机 JSON 接口。不返回模型密钥或支付私钥，也没有把账单标成已付款的入口。"""

from datetime import datetime

from timekanban.aggregate import aggregate
from timekanban.ai_review import answer_coach
from timekanban.catalog import create_category, delete_category, list_categories, update_category
from timekanban.db import delete_override, get_settings, list_targets, save_settings, upsert_override
from timekanban.goals import list_goals, save_goals
from timekanban.pay import billing_view, confirm_by_query, start_checkout


def handle(method, path, query, body, conn, now=None):
    moment = now or datetime.now().astimezone()
    method = method.upper()
    try:
        if method == "GET" and path == "/api/health":
            return 200, {"ok": True, "storage": "local"}
        if method == "GET" and path == "/api/dashboard":
            view = (query or {}).get("view") or "today"
            return 200, aggregate(conn, view, moment)
        if method == "GET" and path == "/api/settings":
            return 200, get_settings(conn)
        if method == "POST" and path == "/api/settings":
            return 200, _update_settings(conn, body)
        if method == "GET" and path == "/api/apps":
            return 200, {"apps": list_targets(conn)}
        if method == "GET" and path == "/api/categories":
            return 200, {"categories": list_categories(conn)}
        if method == "POST" and path == "/api/categories":
            payload = _object(body)
            if payload.get("key"):
                return 200, update_category(conn, payload.get("key"), payload.get("label"), payload.get("color"))
            return 200, create_category(conn, payload.get("label"), payload.get("color"))
        if method == "DELETE" and path == "/api/categories":
            payload = _object(body)
            return 200, delete_category(conn, payload.get("key"))
        if method == "POST" and path == "/api/overrides":
            payload = _object(body)
            return 200, upsert_override(
                conn,
                payload.get("target_key"),
                payload.get("kind"),
                payload.get("category"),
            )
        if method == "DELETE" and path == "/api/overrides":
            payload = _object(body)
            return 200, delete_override(conn, payload.get("target_key"), payload.get("kind"))
        if method == "GET" and path == "/api/billing":
            return 200, billing_view(conn, moment.date().isoformat())
        if method == "POST" and path == "/api/pay/checkout":
            return 200, start_checkout(conn, moment.date().isoformat(), moment)
        if method == "GET" and path == "/api/pay/status":
            return 200, confirm_by_query(conn, (query or {}).get("out_trade_no"), now=moment)
        if method == "GET" and path == "/api/goals":
            day = (query or {}).get("day") or moment.date().isoformat()
            return 200, {"day": day, "items": list_goals(conn, day)}
        if method == "POST" and path == "/api/goals":
            payload = _object(body)
            day = payload.get("day") or moment.date().isoformat()
            return 200, {"day": day, "items": save_goals(conn, day, payload.get("items"))}
        if method == "POST" and path == "/api/coach":
            payload = _object(body)
            report = aggregate(conn, "today", moment)
            facts = report["review"].get("facts") if isinstance(report.get("review"), dict) else None
            if facts is None:
                facts = {"goals": [], "switches": 0, "bursts": [], "sites": [], "anonymous_mode": report["anonymous_mode"]}
            else:
                facts = dict(facts)
                facts["anonymous_mode"] = report["anonymous_mode"]
            return 200, answer_coach(conn, moment.date().isoformat(), payload.get("message"), facts)
        return 404, {"error": "没有这个接口"}
    except ValueError as exc:
        return 400, {"error": str(exc)}


def _update_settings(conn, body):
    payload = _object(body)
    current = get_settings(conn)
    for key in ("anonymous_mode", "cross_device_consent"):
        if key not in payload:
            continue
        if not isinstance(payload[key], bool):
            raise ValueError(f"{key} 需要 true 或 false")
        current[key] = payload[key]
    return save_settings(conn, current["anonymous_mode"], current["cross_device_consent"])


def _object(body):
    if not isinstance(body, dict):
        raise ValueError("需要 JSON 对象")
    return body
