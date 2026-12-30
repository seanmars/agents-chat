"""測試共用的工具: 假 agent, 暫存資料庫, 測試 server."""
import http.client
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path

from agents_chat.agents import build_agent
from agents_chat.room import Room
from agents_chat.server import Server
from agents_chat.store import open_store

FAKE_CLI = Path(__file__).with_name("fake_cli.py")
# 名字 -> (provider, model, effort, 假 CLI 的格式)
AGENTS = {"Claude": ("claude", "opus", "high", "claude"),
          "Codex": ("codex", "gpt-6-sol", "low", "codex"),
          "Gemini": ("antigravity", "gemini-4-neon", "medium", "agy")}


def fake_agents(folder, missing=()):
    """把真正的 CLI 換成假的. missing 中的 agent 是未安裝."""
    return [replace(build_agent(name, *setting), command=("no-such-agent-cli",) if name in missing
                    else (sys.executable, str(FAKE_CLI), kind, name, str(folder)))
            for name, (*setting, kind) in AGENTS.items()]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(check, message, timeout=15):
    end = time.monotonic() + timeout
    while not (result := check()):
        if time.monotonic() > end:
            raise AssertionError(f"等待逾時: {message}")
        time.sleep(0.01)
    return result


class RoomCase(unittest.TestCase):
    missing = ()

    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.calls_dir = self.folder / "calls"
        self.calls_dir.mkdir()
        self.store = open_store(self.folder / "data")
        self.addCleanup(self.store.db.close)
        self.workspace = self.folder / "workspace"
        self.room = Room(fake_agents(self.calls_dir, self.missing), self.store, self.workspace)
        self.addCleanup(self._stop)

    def _stop(self):
        runs = list(self.room.runs.values())
        self.room.stop_all()
        wait_until(lambda: not any(run.active for run in runs), "執行緒結束")

    def send(self, text, chat=None, chain=0, parallel=True):
        """送出訊息, 不等待發言. chat 是 None 時建立新對話. 回傳對話 ID."""
        if chat is None:
            chat = self.room.create(text)
        self.room.send(chat, text, chain, parallel)
        return chat

    def ask(self, text, chat=None, **options):
        """送出訊息, 等全部發言結束. 回傳對話 ID."""
        chat = self.send(text, chat, **options)
        self.wait_idle(chat)
        return chat

    def wait_idle(self, chat):
        def idle():
            with self.room.cond:
                return not self.room.runs[chat].active
        wait_until(idle, "發言結束")

    def messages(self, chat):
        with self.room.cond:
            return self.store.messages(chat)

    def said(self, chat):
        """agent 的發言, 依存入的順序."""
        return [(m["who"], m["text"]) for m in self.messages(chat) if m["who"] != "使用者"]

    def calls(self, name=None):
        """假 CLI 收到的呼叫, 依啟動順序."""
        calls = [json.loads(p.read_text(encoding="utf-8"))
                 for p in sorted(self.calls_dir.glob("*.json"))]
        return [c for c in calls if name in (None, c["name"])]

    def wait_calls(self, count, name=None):
        wait_until(lambda: len(self.calls(name)) >= count, f"{count} 次 CLI 呼叫")
        return self.calls(name)

    def open_gate(self, name):
        (self.calls_dir / name).touch()


class ServerCase(RoomCase):
    def setUp(self):
        super().setUp()
        self.port = free_port()
        self.server = self.make_server()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def make_server(self):
        return Server(self.room, self.port)

    def connect(self, method, path, data=None, headers=None):
        """送出 request, 回傳還沒讀取內容的 response."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        self.addCleanup(connection.close)
        body = None if data is None else json.dumps(data).encode()
        base = {} if data is None else {"Content-Type": "application/json"}
        connection.request(method, path, body, {**base, **(headers or {})})
        return connection.getresponse()

    def request(self, method, path, data=None, headers=None):
        """回傳 (status, body)."""
        response = self.connect(method, path, data, headers)
        return response.status, response.read()

    def api(self, method, path, data=None, headers=None):
        """回傳 (status, 解析後的 JSON)."""
        status, body = self.request(method, path, data, headers)
        return status, json.loads(body) if body else None
