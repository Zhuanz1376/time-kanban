"""付费之后才向智谱要今日解读。没有密钥或没有付款时不编造正文。"""

import json
import os
from datetime import datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from timekanban.pay import checkout_ready, day_unlocked

MODEL = "glm-4.7-flash"
ENDPOINT = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
KNOWLEDGE_PATH = Path(__file__).resolve().parent / "knowledge" / "coach.md"


def zhipu_key():
    return (os.environ.get("TIMEKANBAN_ZHIPU_API_KEY") or os.environ.get("ZHIPU_API_KEY") or "").strip()


def build_review(conn, day, facts, now=None, complete=None):
    unlocked = day_unlocked(conn, day)
    key = zhipu_key()
    anonymous = 1 if facts.get("anonymous_mode") else 0
    stored = _stored(conn, day)
    if unlocked and stored and stored["anonymous_mode"] == anonymous and stored["body"]:
        return _ready(stored["body"], bool(key))
    if not unlocked:
        return _locked(bool(key), False, None)
    if not key:
        return _locked(False, True, "已经解锁，但还没有模型密钥，所以不会编一段解读。")
    if stored and stored["anonymous_mode"] != anonymous:
        conn.execute("DELETE FROM reviews WHERE day = ?", (day,))
        conn.commit()
    caller = complete or _complete
    text = caller(_messages(facts), key)
    if not text:
        return _locked(True, True, "模型没有返回解读。")
    moment = now or datetime.now().astimezone()
    conn.execute(
        """
        INSERT INTO reviews (day, body, anonymous_mode, created_at) VALUES (?, ?, ?, ?)
        ON CONFLICT(day) DO UPDATE SET body = excluded.body, anonymous_mode = excluded.anonymous_mode
        """,
        (day, text, anonymous, moment.isoformat(timespec="seconds")),
    )
    conn.commit()
    return _ready(text, True)


def answer_coach(conn, day, message, facts, complete=None):
    text = (message or "").strip()
    if not text:
        raise ValueError("需要一句话")
    if len(text) > 200 or any(char in text for char in "\r\n"):
        raise ValueError("这句话太长")
    unlocked = day_unlocked(conn, day)
    key = zhipu_key()
    if not unlocked:
        return _coach(False, False, bool(key), False, None, "今日解读还没解锁。这里不会把今天的记录写成回复。")
    if not key:
        return _coach(False, False, False, True, None, "已经解锁，但还没有模型密钥，所以不会编一段回复。")
    caller = complete or _complete
    messages = _messages(facts)
    messages.append({"role": "user", "content": "请只根据上面的事实回答这个问题，不要改明天的目标：" + text})
    reply = caller(messages, key)
    if not reply:
        return _coach(False, False, True, True, None, "模型没有返回回复。")
    return _coach(True, True, True, True, reply, reply)


def knowledge_text():
    return KNOWLEDGE_PATH.read_text(encoding="utf-8").strip()


def model_messages(facts):
    return _messages(facts)


def _messages(facts):
    public = {
        "goals": facts.get("goals") or [],
        "switches": facts.get("switches") or 0,
        "bursts": facts.get("bursts") or [],
        "sites": facts.get("sites") or [],
        "demo_data": bool(facts.get("demo_data")),
    }
    return [
        {
            "role": "system",
            "content": knowledge_text() + "\n\n下面这份 JSON 是今天已经记下的事实。只使用里面的数字和名字。",
        },
        {"role": "user", "content": json.dumps(public, ensure_ascii=False)},
    ]


def _complete(messages, key):
    payload = json.dumps({"model": MODEL, "messages": messages}, ensure_ascii=False).encode("utf-8")
    request = Request(
        ENDPOINT,
        data=payload,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None
    choices = body.get("choices") or []
    if not choices:
        return None
    content = ((choices[0].get("message") or {}).get("content") or "").strip()
    return content or None


def _stored(conn, day):
    return conn.execute("SELECT body, anonymous_mode FROM reviews WHERE day = ?", (day,)).fetchone()


def _locked(model_on, unlocked, notice):
    return {
        "status": "locked",
        "generated": False,
        "model_configured": model_on,
        "payment_connected": checkout_ready(),
        "checkout_ready": checkout_ready(),
        "ai_unlocked": unlocked,
        "text": None,
        "notice": notice,
    }


def _ready(text, model_on):
    return {
        "status": "ready",
        "generated": True,
        "model_configured": model_on,
        "payment_connected": checkout_ready(),
        "checkout_ready": checkout_ready(),
        "ai_unlocked": True,
        "text": text,
        "notice": None,
    }


def _coach(answered, generated, model_on, unlocked, text, notice):
    return {
        "answered": answered,
        "generated": generated,
        "model_configured": model_on,
        "payment_connected": checkout_ready(),
        "checkout_ready": checkout_ready(),
        "ai_unlocked": unlocked,
        "text": text if generated else None,
        "notice": notice,
    }
