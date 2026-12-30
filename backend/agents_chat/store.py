"""以 SQLite 存取對話."""
import json
import re
import secrets
import sqlite3
import time
import uuid
from datetime import datetime

from .config import USER
from .mentions import strip_mentions

OLD_NAMES = ("Claude", "Codex", "Gemini")  # 舊版固定的 agent 名字

SCHEMA = """
    CREATE TABLE IF NOT EXISTS chats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        updated TEXT NOT NULL,
        uuid TEXT);  -- UUIDv7, 也是對話資料夾的名稱
    CREATE UNIQUE INDEX IF NOT EXISTS chats_uuid ON chats(uuid);
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
        who TEXT NOT NULL,
        text TEXT NOT NULL,
        kind TEXT NOT NULL,
        time TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat_id, id);
    CREATE TABLE IF NOT EXISTS sessions (
        chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
        who TEXT NOT NULL,
        provider TEXT NOT NULL,  -- 同名的 agent 可能改用其他 provider, 這時不能續接
        session TEXT NOT NULL,
        seen INTEGER NOT NULL,  -- 這個 session 看過的最後一則 messages.id
        PRIMARY KEY (chat_id, who));
"""


def open_store(folder):
    """開啟資料夾中的 chats.db, 不存在時會建立."""
    folder.mkdir(exist_ok=True)
    store = Store(folder / "chats.db")
    _import_old(store, folder / "current.json")
    return store


def _import_old(store, old):
    """把舊版的 current.json 搬進 SQLite, 原檔改名保留."""
    if not old.exists():
        return
    try:
        messages = json.loads(old.read_text(encoding="utf-8"))
        day = datetime.fromtimestamp(old.stat().st_mtime).strftime("%Y-%m-%d ")
        if messages:
            chat = store.create(strip_mentions(messages[0]["text"], OLD_NAMES))
            for m in messages:
                store.add(chat, m["who"], m["text"], m["kind"], day + m["time"] + ":00")
        old.replace(old.with_name("current.json.imported"))
    except (ValueError, KeyError, TypeError) as err:
        print(f"舊對話 current.json 無法匯入,已略過:{err!r}")


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def uuid7():
    """產生 UUIDv7 (RFC 9562): 48 bit 的毫秒時間, 其餘是亂數. Python 3.14 才有內建的 uuid.uuid7."""
    value = time.time_ns() // 1_000_000 << 80 | secrets.randbits(80)
    value = value & ~(0xF << 76) | 7 << 76  # version
    value = value & ~(0b11 << 62) | 0b10 << 62  # variant
    return str(uuid.UUID(int=value))


class Store:
    """對話的存取. 連線由多條執行緒共用, 所有方法都要在持有 Room.cond 時呼叫."""

    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self._add_uuid()
        self._drop_old_sessions()
        self.db.executescript(SCHEMA)

    def _add_uuid(self):
        """替舊版資料庫的對話補上 UUID.

        舊的 session 記得的是所有對話共用的資料夾, 所以一併刪除, 下次改用新的 session."""
        columns = [x["name"] for x in self.db.execute("PRAGMA table_info(chats)")]
        if not columns or "uuid" in columns:
            return
        with self.db:
            self.db.execute("BEGIN")  # sqlite3 不會替 ALTER 和 DROP 自動開始 transaction
            self.db.execute("ALTER TABLE chats ADD COLUMN uuid TEXT")
            for row in self.db.execute("SELECT id FROM chats ORDER BY id").fetchall():
                self.db.execute("UPDATE chats SET uuid = ? WHERE id = ?", (uuid7(), row["id"]))
            self.db.execute("DROP TABLE IF EXISTS sessions")

    def _drop_old_sessions(self):
        """舊版的 session 沒有記錄 provider, 無法判斷能不能續接. 刪除後會改用新的 session."""
        columns = [x["name"] for x in self.db.execute("PRAGMA table_info(sessions)")]
        if columns and "provider" not in columns:
            with self.db:
                self.db.execute("DROP TABLE sessions")

    def create(self, first_text, when=None):
        title = " ".join(first_text.split())[:40] or "未命名對話"
        with self.db:
            return self.db.execute("INSERT INTO chats(title, updated, uuid) VALUES (?, ?, ?)",
                                   (title, when or now(), uuid7())).lastrowid

    def add(self, chat, who, text, kind="msg", when=None):
        """加入訊息, 回傳 messages.id."""
        when = when or now()
        with self.db:
            message = self.db.execute(
                "INSERT INTO messages(chat_id, who, text, kind, time) VALUES (?,?,?,?,?)",
                (chat, who, text, kind, when)).lastrowid
            self.db.execute("UPDATE chats SET updated = ? WHERE id = ?", (when, chat))
        return message

    def delete(self, chat):
        with self.db:
            self.db.execute("DELETE FROM chats WHERE id = ?", (chat,))

    def exists(self, chat):
        return self.db.execute("SELECT 1 FROM chats WHERE id = ?",
                               (chat,)).fetchone() is not None

    def uuid(self, chat):
        """對話不存在時是 None."""
        row = self.db.execute("SELECT uuid FROM chats WHERE id = ?", (chat,)).fetchone()
        return row and row["uuid"]

    def chats(self):
        """last 是最後一則訊息的 ID."""
        return [dict(x) for x in self.db.execute("""
            SELECT id, uuid, title, updated,
                   (SELECT max(id) FROM messages WHERE chat_id = chats.id) AS last
            FROM chats ORDER BY updated DESC, id DESC""")]

    def messages(self, chat):
        return [dict(x) for x in self.db.execute(
            "SELECT id, who, text, kind, time FROM messages WHERE chat_id = ? ORDER BY id",
            (chat,))]

    def take_session(self, chat, who, provider):
        """取出並刪除 session, 回傳 (session, seen). 其他 provider 的 session 只會刪除.

        發言成功才用 save_session 寫回. 停止, 失敗或程式中斷時 session 的內容
        會和聊天室不一致, 所以不寫回, 下次改用新的 session 重送完整對話."""
        row = self.db.execute("SELECT provider, session, seen FROM sessions WHERE chat_id = ? AND who = ?",
                              (chat, who)).fetchone()
        if row is None:
            return None, 0
        with self.db:
            self.db.execute("DELETE FROM sessions WHERE chat_id = ? AND who = ?", (chat, who))
        return (row["session"], row["seen"]) if row["provider"] == provider else (None, 0)

    def save_session(self, chat, who, provider, session, seen):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO sessions(chat_id, who, provider, session, seen)"
                " VALUES (?, ?, ?, ?, ?)", (chat, who, provider, session, seen))

    def search(self, query):
        """找標題或內容含有關鍵字的對話, 附上最近一則符合的片段."""
        like = "%" + re.sub(r"([\\%_])", r"\\\1", query) + "%"
        rows = self.db.execute("""
            SELECT c.id, c.uuid, c.title, c.updated, m.who, m.text,
                   (SELECT max(id) FROM messages WHERE chat_id = c.id) AS last
            FROM chats c
            LEFT JOIN messages m ON m.id = (
                SELECT max(id) FROM messages
                WHERE chat_id = c.id AND text LIKE ? ESCAPE '\\')
            WHERE m.id IS NOT NULL OR c.title LIKE ? ESCAPE '\\'
            ORDER BY c.updated DESC, c.id DESC LIMIT 100""", (like, like))
        found = []
        for row in rows:
            item = {k: row[k] for k in ("id", "uuid", "title", "updated", "last")}
            if row["text"]:
                text = " ".join(row["text"].split())
                at = max(0, text.lower().find(query.lower()) - 15)
                item["snippet"] = (f"{'你' if row['who'] == USER else row['who']}:"
                                   f"{'…' if at else ''}{text[at:at + 60]}")
            found.append(item)
        return found
