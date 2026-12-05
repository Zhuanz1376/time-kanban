"""支付宝网页支付。付款是否成功只认验签后的通知，或服务端查单。"""

import os
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.domain.AlipayTradeCloseModel import AlipayTradeCloseModel
from alipay.aop.api.domain.AlipayTradeFastpayRefundQueryModel import AlipayTradeFastpayRefundQueryModel
from alipay.aop.api.domain.AlipayTradePagePayModel import AlipayTradePagePayModel
from alipay.aop.api.domain.AlipayTradeQueryModel import AlipayTradeQueryModel
from alipay.aop.api.domain.AlipayTradeRefundModel import AlipayTradeRefundModel
from alipay.aop.api.request.AlipayTradeCloseRequest import AlipayTradeCloseRequest
from alipay.aop.api.request.AlipayTradeFastpayRefundQueryRequest import AlipayTradeFastpayRefundQueryRequest
from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest
from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest
from alipay.aop.api.request.AlipayTradeRefundRequest import AlipayTradeRefundRequest
from alipay.aop.api.util.SignatureUtils import get_sign_content, verify_with_rsa

PRICE = "0.99"
SUBJECT = "解锁今日 AI 深度分析"
SANDBOX_GATEWAY = "https://openapi-sandbox.dl.alipaydev.com/gateway.do"
LIVE_GATEWAY = "https://openapi.alipay.com/gateway.do"
PAID_STATUSES = {"TRADE_SUCCESS", "TRADE_FINISHED"}


def payment_config():
    mode = os.environ.get("TIMEKANBAN_ALIPAY_ENV", "sandbox").strip().lower()
    gateway = os.environ.get("ALIPAY_GATEWAY", "").strip()
    if not gateway:
        gateway = LIVE_GATEWAY if mode == "live" else SANDBOX_GATEWAY
    return {
        "app_id": os.environ.get("ALIPAY_APP_ID", "").strip(),
        "private_key": _normalize_key(os.environ.get("ALIPAY_PRIVATE_KEY", "")),
        "alipay_public_key": _normalize_key(os.environ.get("ALIPAY_PUBLIC_KEY", "")),
        "seller_id": os.environ.get("ALIPAY_SELLER_ID", "").strip(),
        "seller_email": os.environ.get("ALIPAY_SELLER_EMAIL", "").strip(),
        "gateway": gateway,
        "live": mode == "live",
        "public_base": os.environ.get("TIMEKANBAN_PUBLIC_BASE_URL", "").strip().rstrip("/"),
    }


def checkout_ready(config=None):
    current = config or payment_config()
    return bool(
        current["app_id"]
        and current["private_key"]
        and current["alipay_public_key"]
        and _public_base_ok(current["public_base"])
    )


def billing_view(conn, day):
    ready = checkout_ready()
    unlocked = day_unlocked(conn, day)
    if unlocked:
        message = "今天的解读已经由支付宝确认解锁。"
    elif ready:
        message = "¥0.99。点按钮会打开支付宝收银台。页面跳回来还不算付款成功，要等通知或查单确认。"
    else:
        message = "支付还没配齐，按钮保持停用。需要沙箱应用、支付宝公钥，以及一个公网 HTTPS 通知地址。"
    return {
        "ai_unlocked": unlocked,
        "price_cny": PRICE,
        "payment_connected": ready,
        "checkout_ready": ready,
        "free_includes": ["时长", "分类分布", "趋势"],
        "paid_includes": ["AI 今日解读：一段总结", "一条建议"],
        "message": message,
    }


def day_unlocked(conn, day):
    row = conn.execute(
        "SELECT 1 FROM orders WHERE day = ? AND status = 'paid' AND total_amount = ? LIMIT 1",
        (day, PRICE),
    ).fetchone()
    return row is not None


def new_out_trade_no(day):
    stamp = day.replace("-", "")
    return f"tk{stamp}{uuid.uuid4().hex[:16]}"


def start_checkout(conn, day, now):
    config = payment_config()
    if not checkout_ready(config):
        raise ValueError("支付还没配齐")
    if day_unlocked(conn, day):
        raise ValueError("今天已经解锁")
    trade_no = new_out_trade_no(day)
    stamp = now.isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO orders (
          out_trade_no, day, total_amount, subject, status, created_at
        ) VALUES (?, ?, ?, ?, 'created', ?)
        """,
        (trade_no, day, PRICE, SUBJECT, stamp),
    )
    conn.commit()
    try:
        form = _page_pay_form(config, trade_no)
    except Exception as exc:
        raise ValueError("没能打开收银台") from exc
    return {"out_trade_no": trade_no, "form_html": form}


def handle_notify(conn, params, now=None):
    config = payment_config()
    if not config["alipay_public_key"] or not config["app_id"]:
        return "fail"
    if not _signature_ok(params, config["alipay_public_key"]):
        return "fail"
    if not _seller_ok(config, params.get("seller_id"), params.get("seller_email")):
        return "fail"
    order = _order(conn, params.get("out_trade_no"))
    if order is None or not _order_matches(order, params, config):
        return "fail"
    moment = now or datetime.now().astimezone()
    _remember_notify(conn, params, moment)
    if _is_paid_notification(params):
        _mark_paid(conn, order["out_trade_no"], params.get("trade_no") or "", params.get("trade_status") or "", moment)
    return "success"


def confirm_by_query(conn, out_trade_no, now=None, query_fn=None):
    order = _order(conn, out_trade_no)
    if order is None:
        raise ValueError("没有这笔订单")
    if order["status"] == "paid":
        return _status_payload(conn, order)
    config = payment_config()
    if not checkout_ready(config):
        return _status_payload(conn, order)
    finder = query_fn or (lambda trade: _sdk_query(config, trade))
    result = finder(order["out_trade_no"]) or {}
    if result.get("code") != "10000":
        return _status_payload(conn, order)
    if (
        result.get("out_trade_no") == order["out_trade_no"]
        and _amount_ok(order["total_amount"], result.get("total_amount"))
        and result.get("trade_status") in PAID_STATUSES
    ):
        moment = now or datetime.now().astimezone()
        _mark_paid(conn, order["out_trade_no"], result.get("trade_no") or "", result.get("trade_status"), moment)
        order = _order(conn, out_trade_no)
    return _status_payload(conn, order)


def query_refund(conn, out_trade_no, out_request_no):
    config = payment_config()
    if not checkout_ready(config):
        raise ValueError("支付还没配齐")
    request = AlipayTradeFastpayRefundQueryRequest()
    model = AlipayTradeFastpayRefundQueryModel()
    model.out_trade_no = out_trade_no
    model.out_request_no = out_request_no
    request.biz_model = model
    result = _sdk_execute(config, request, "alipay_trade_fastpay_refund_query_response")
    if result.get("refund_status") == "REFUND_SUCCESS":
        conn.execute("UPDATE refunds SET status = 'refunded' WHERE out_request_no = ?", (out_request_no,))
        conn.commit()
    return {"code": result.get("code"), "refund_status": result.get("refund_status")}


def close_trade(conn, out_trade_no):
    order = _order(conn, out_trade_no)
    if order is None:
        raise ValueError("没有这笔订单")
    if order["status"] == "paid":
        raise ValueError("已付款的订单不能关闭")
    config = payment_config()
    if not checkout_ready(config):
        raise ValueError("支付还没配齐")
    result = _sdk_execute(config, _close_request(out_trade_no), "alipay_trade_close_response")
    if result.get("code") == "10000":
        conn.execute("UPDATE orders SET status = 'closed', trade_status = 'TRADE_CLOSED' WHERE out_trade_no = ?", (out_trade_no,))
        conn.commit()
    return {"out_trade_no": out_trade_no, "code": result.get("code")}


def refund_trade(conn, out_trade_no, out_request_no, refund_amount):
    order = _order(conn, out_trade_no)
    if order is None or order["status"] != "paid":
        raise ValueError("只有已付款的订单可以退款")
    amount = _money(refund_amount)
    if amount is None or amount <= 0 or amount > _money(order["total_amount"]):
        raise ValueError("退款金额无效")
    request_no = (out_request_no or "").strip()
    if not request_no:
        raise ValueError("需要退款单号")
    existing = conn.execute("SELECT refund_amount FROM refunds WHERE out_request_no = ?", (request_no,)).fetchone()
    if existing and existing["refund_amount"] != f"{amount:.2f}":
        raise ValueError("同一退款单号不能改金额")
    config = payment_config()
    if not checkout_ready(config):
        raise ValueError("支付还没配齐")
    if existing is None:
        conn.execute(
            "INSERT INTO refunds (out_request_no, out_trade_no, refund_amount, status) VALUES (?, ?, ?, 'pending')",
            (request_no, out_trade_no, f"{amount:.2f}"),
        )
        conn.commit()
    result = _sdk_execute(
        config,
        _refund_request(out_trade_no, f"{amount:.2f}", request_no),
        "alipay_trade_refund_response",
    )
    status = "accepted" if result.get("code") == "10000" else "unknown"
    conn.execute("UPDATE refunds SET status = ? WHERE out_request_no = ?", (status, request_no))
    conn.commit()
    return {"out_trade_no": out_trade_no, "out_request_no": request_no, "code": result.get("code"), "fund_change": result.get("fund_change")}


def return_page(conn, out_trade_no, now=None):
    trade = (out_trade_no or "").strip()
    paid = False
    if trade:
        try:
            paid = confirm_by_query(conn, trade, now=now)["paid"]
        except ValueError:
            paid = False
    if paid:
        state = "支付宝已确认这笔付款。回到本机看板即可看到今日解读。"
    else:
        state = "页面跳转本身不是付款成功。本机看板会再向支付宝查一次。"
    body = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>付款确认</title></head>
<body><p>{state}</p><p>时长数据仍只在你自己的电脑上。</p></body></html>"""
    return body


def _page_pay_form(config, out_trade_no):
    request = AlipayTradePagePayRequest()
    base = config["public_base"]
    request.notify_url = base + "/api/pay/notify"
    request.return_url = base + "/pay/return"
    model = AlipayTradePagePayModel()
    model.out_trade_no = out_trade_no
    model.total_amount = PRICE
    model.subject = SUBJECT
    model.product_code = "FAST_INSTANT_TRADE_PAY"
    request.biz_model = model
    return _client(config).page_execute(request)


def _sdk_query(config, out_trade_no):
    return _sdk_execute(config, _query_request(out_trade_no), "alipay_trade_query_response")


def _query_request(out_trade_no):
    request = AlipayTradeQueryRequest()
    model = AlipayTradeQueryModel()
    model.out_trade_no = out_trade_no
    request.biz_model = model
    return request


def _close_request(out_trade_no):
    request = AlipayTradeCloseRequest()
    model = AlipayTradeCloseModel()
    model.out_trade_no = out_trade_no
    request.biz_model = model
    return request


def _refund_request(out_trade_no, amount, request_no):
    request = AlipayTradeRefundRequest()
    model = AlipayTradeRefundModel()
    model.out_trade_no = out_trade_no
    model.refund_amount = amount
    model.out_request_no = request_no
    model.refund_reason = "解锁退款"
    request.biz_model = model
    return request


def _sdk_execute(config, request, response_key):
    import json
    raw = _client(config).execute(request)
    payload = json.loads(raw)
    return payload.get(response_key, {})


def _client(config):
    client_config = AlipayClientConfig()
    client_config.server_url = config["gateway"]
    client_config.app_id = config["app_id"]
    client_config.app_private_key = config["private_key"]
    client_config.alipay_public_key = config["alipay_public_key"]
    client_config.charset = "utf-8"
    client_config.sign_type = "RSA2"
    return DefaultAlipayClient(alipay_client_config=client_config)


def _signature_ok(params, public_key):
    sign = params.get("sign")
    if not sign:
        return False
    unsigned = {
        key: value
        for key, value in params.items()
        if key not in {"sign", "sign_type"} and value not in (None, "")
    }
    try:
        message = get_sign_content(unsigned).encode("utf-8")
        return verify_with_rsa(public_key, message, sign)
    except Exception:
        return False


def _seller_ok(config, seller_id, seller_email):
    expected_id = config.get("seller_id")
    expected_email = config.get("seller_email")
    if not expected_id and not expected_email:
        return True
    return bool(expected_id and seller_id == expected_id) or bool(expected_email and seller_email == expected_email)


def _order_matches(order, params, config):
    return (
        params.get("app_id") == config["app_id"]
        and params.get("out_trade_no") == order["out_trade_no"]
        and _amount_ok(order["total_amount"], params.get("total_amount"))
    )


def _is_paid_notification(params):
    return params.get("trade_status") in PAID_STATUSES and not any(
        params.get(key) for key in ("out_biz_no", "gmt_refund", "refund_fee")
    )


def _amount_ok(expected, actual):
    left = _money(expected)
    right = _money(actual)
    return left is not None and left == right


def _money(value):
    try:
        return Decimal(str(value).strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, AttributeError):
        return None


def _remember_notify(conn, params, moment):
    notify_id = (params.get("notify_id") or "").strip()
    if not notify_id:
        return
    conn.execute(
        """
        INSERT INTO pay_notifies (notify_id, out_trade_no, trade_no, trade_status, created_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(notify_id) DO NOTHING
        """,
        (
            notify_id,
            params.get("out_trade_no") or "",
            params.get("trade_no") or "",
            params.get("trade_status") or "",
            moment.isoformat(timespec="seconds"),
        ),
    )
    conn.commit()


def _mark_paid(conn, out_trade_no, trade_no, trade_status, moment):
    conn.execute(
        """
        UPDATE orders
        SET status = 'paid', trade_no = ?, trade_status = ?, paid_at = ?
        WHERE out_trade_no = ? AND status != 'paid'
        """,
        (trade_no, trade_status, moment.isoformat(timespec="seconds"), out_trade_no),
    )
    conn.commit()


def _order(conn, out_trade_no):
    if not out_trade_no:
        return None
    return conn.execute("SELECT * FROM orders WHERE out_trade_no = ?", (out_trade_no,)).fetchone()


def _status_payload(conn, order):
    return {
        "out_trade_no": order["out_trade_no"],
        "paid": order["status"] == "paid",
        "trade_status": order["trade_status"],
        "ai_unlocked": day_unlocked(conn, order["day"]),
    }


def _public_base_ok(url):
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and host not in {"", "localhost", "127.0.0.1", "::1"}


def _normalize_key(value):
    return (value or "").strip().replace("\\n", "\n")
