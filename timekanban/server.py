"""本机看板服务。只监听回环地址，页面和接口都从本地 SQLite 读。"""

import argparse
import json
import os
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from timekanban.api import handle
from timekanban.db import connect, default_db_path
from timekanban.envfile import load_dotenv
from timekanban.pay import handle_notify, return_page

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}


def make_handler(conn, now_fn=None, web_root=None):
    clock = now_fn or (lambda: datetime.now().astimezone())
    root = Path(web_root or WEB_ROOT).resolve()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def do_DELETE(self):
            self._dispatch("DELETE")

        def _dispatch(self, method):
            parsed = urlparse(self.path)
            if parsed.path == "/api/pay/notify" and method == "POST":
                self._notify(parsed)
                return
            if parsed.path == "/pay/return" and method == "GET":
                self._return(parsed)
                return
            if parsed.path.startswith("/api/"):
                self._api(method, parsed)
                return
            if method != "GET":
                self._json(405, {"error": "这个地址只接受 GET"})
                return
            self._static(parsed.path)

        def _api(self, method, parsed):
            raw = self._read_body()
            if raw is None:
                return
            body = None
            if raw:
                try:
                    body = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    self._json(400, {"error": "JSON 无法解析"})
                    return
            query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
            status, payload = handle(method, parsed.path, query, body, conn, now=clock())
            self._json(status, payload)

        def _notify(self, parsed):
            raw = self._read_body()
            if raw is None:
                return
            params = {key: values[-1] for key, values in parse_qs(raw.decode("utf-8", errors="replace")).items()}
            text = handle_notify(conn, params, now=clock())
            body = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _return(self, parsed):
            query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
            page = return_page(conn, query.get("out_trade_no"), now=clock()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(page)

        def _read_body(self):
            raw_length = self.headers.get("Content-Length") or "0"
            try:
                length = int(raw_length)
            except ValueError:
                self._json(400, {"error": "请求长度不合法"})
                return None
            if length < 0 or length > 1_000_000:
                self._json(400 if length < 0 else 413, {"error": "请求长度不合法" if length < 0 else "请求过大"})
                return None
            return self.rfile.read(length) if length else b""

        def _json(self, status, payload):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _static(self, path):
            file = _resolve_static(root, path)
            if file is None:
                body = "找不到页面".encode("utf-8")
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            data = file.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", CONTENT_TYPES.get(file.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):
            return

    return Handler


def _resolve_static(root, path):
    relative = "index.html" if path in {"", "/"} else path.lstrip("/")
    candidate = (root / relative).resolve()
    if root != candidate and root not in candidate.parents:
        return None
    if not candidate.is_file():
        return None
    return candidate


def main(argv=None):
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    parser = argparse.ArgumentParser(description="在本机打开时间看板")
    parser.add_argument("--host", default=os.environ.get("TIMEKANBAN_HOST") or "127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("TIMEKANBAN_PORT") or "8765"))
    parser.add_argument("--db", default=None)
    args = parser.parse_args(argv)
    if args.host not in LOOPBACK:
        print("看板只监听本机回环地址（127.0.0.1、localhost 或 ::1）。", file=sys.stderr)
        return 2
    path = args.db or default_db_path()
    conn = connect(path)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(conn))
    shown = "127.0.0.1" if args.host == "localhost" else args.host
    print(f"时间看板已在本机启动：http://{shown}:{args.port}")
    print(f"数据库：{path}")
    print("只监听回环地址，用量数据不会上传。Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
