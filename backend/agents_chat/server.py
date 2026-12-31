"""HTTP 層: JSON API, 以及 frontend/dist 的靜態檔案."""
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .config import FRONTEND, MAX_CHAIN, MAX_UPLOAD
from .room import Busy

# 不用 mimetypes: 它會讀 Windows registry, .js 可能變成 text/plain 而無法執行
CONTENT_TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
CHAT_PATH = re.compile(r"/api/chats/(\d{1,18})(/stop|/stream|/files)?")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows 的 reuse 會讓兩個程式同時佔用同一個 port
    allow_reuse_address = os.name != "nt"

    def __init__(self, room, port, dev_origin=None):
        # 只綁定本機, 同網路的其他裝置連不進來
        super().__init__(("127.0.0.1", port), Handler)
        self.room = room
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.origins = {f"http://{host}" for host in self.hosts}
        if dev_origin:  # Vite 開發伺服器的頁面
            self.origins.add(dev_origin)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self._allowed():
            return self._json(403, {"error": "forbidden"})
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        room = self.server.room
        if url.path == "/api/agents":
            return self._json(200, room.list_agents())
        if url.path == "/api/chats":
            return self._json(200, room.list_chats(query.get("q", [""])[0].strip()))
        chat, action = self._chat_path()
        if chat and action in (None, "/files"):
            try:
                return self._json(200, room.list_files(chat) if action else room.history(chat))
            except KeyError:
                return self._json(404, {"error": "not found"})
        if action == "/stream":
            turn = room.current_turn(chat)
            return self._stream(turn) if turn else self._empty()
        self._static(url.path)

    def do_POST(self):
        chat, action = self._chat_path()
        # 兩種 Content-Type 都會讓其他網站的呼叫先經過 CORS preflight
        expected = "application/octet-stream" if action == "/files" else "application/json"
        if not self._allowed() or self.headers.get("Content-Type") != expected:
            return self._json(403, {"error": "forbidden"})
        room = self.server.room
        if action == "/files":
            return self._save_file(chat)
        if action == "/stop":
            room.stop(chat)
            return self._json(200, {"ok": True})
        try:
            data = self._body()
            if action == "/stream":
                return self._start_turn(chat, data)
            if self.path == "/api/chats":
                return self._json(200, {"id": room.create(self._text(data))})
        except (ValueError, KeyError, TypeError):
            return self._json(400, {"error": "bad request"})
        self._json(404, {"error": "not found"})

    def do_DELETE(self):
        if not self._allowed():
            return self._json(403, {"error": "forbidden"})
        chat, action = self._chat_path()
        if not chat or action:
            return self._json(404, {"error": "not found"})
        self.server.room.delete(chat)
        self._json(200, {"ok": True})

    # ---------- 路由 ----------

    def _chat_path(self):
        """從 /api/chats/{id}{action} 取出 (id, action). 不符合時回傳 (None, None)."""
        match = CHAT_PATH.fullmatch(urlsplit(self.path).path)
        return (int(match[1]), match[2]) if match else (None, None)

    def _save_file(self, chat):
        try:
            name = parse_qs(urlsplit(self.path).query)["name"][0]
            size = int(self.headers["Content-Length"])
            if size < 0:
                raise ValueError("negative size")
        except (KeyError, TypeError, ValueError):
            return self._json(400, {"error": "bad request"})
        if size > MAX_UPLOAD:
            return self._json(413, {"error": "too large"})
        data = self.rfile.read(size)
        if len(data) < size:  # 瀏覽器中途斷線, 不要留下不完整的檔案
            return
        try:
            self._json(200, {"path": self.server.room.save_file(chat, name, data)})
        except KeyError:
            self._json(404, {"error": "not found"})
        except OSError:
            self._json(500, {"error": "cannot save"})

    def _start_turn(self, chat, data):
        options = self._options(data)
        try:
            turn = self.server.room.send(chat, *options)
        except KeyError:
            return self._json(404, {"error": "not found"})
        except Busy:
            return self._json(409, {"error": "busy"})
        self._stream(turn)

    def _stream(self, turn):
        """以 AI SDK 的 UI message stream protocol 送出 turn. 瀏覽器斷線不影響 agent."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("x-vercel-ai-ui-message-stream", "v1")
        self.end_headers()
        try:
            if turn:  # 沒有點名時不送 start, 畫面才不會出現空白的訊息
                self._event({"type": "start", "messageId": turn.id})
                for part, reply in self.server.room.watch(turn):
                    self._event({"type": "data-reply", "id": part, "data": reply})
                self._event({"type": "finish"})
            self.wfile.write(b"data: [DONE]\n\n")
        except ConnectionError:
            pass

    def _event(self, data):
        self.wfile.write(f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8"))

    def _static(self, path):
        file = (FRONTEND / (path.lstrip("/") or "index.html")).resolve()
        content_type = CONTENT_TYPES.get(file.suffix)
        if not (content_type and file.is_relative_to(FRONTEND) and file.is_file()):
            return self._json(404, {"error": "not found"})
        self._reply(200, file.read_bytes(), content_type)

    # ---------- 共用 ----------

    def _body(self):
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if not isinstance(data, dict):
            raise ValueError("not an object")
        return data

    def _options(self, data):
        """回傳 (text, chain, parallel)."""
        return (self._text(data), max(0, min(int(data.get("chain", 0)), MAX_CHAIN)),
                bool(data.get("parallel", True)))

    @staticmethod
    def _text(data):
        text = str(data["text"]).strip()
        if not text:
            raise ValueError("empty")
        return text

    def _allowed(self):
        """擋掉其他網站偷偷呼叫這個本機服務."""
        origin = self.headers.get("Origin")
        return (self.headers.get("Host") in self.server.hosts
                and (origin is None or origin in self.server.origins))

    def _empty(self):
        self.send_response(204)
        self.end_headers()

    def _json(self, code, data):
        self._reply(code, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                    "application/json")

    def _reply(self, code, raw, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        try:
            self.wfile.write(raw)
        except ConnectionError:
            pass
