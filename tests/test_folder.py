"""每個對話專用的資料夾."""
import sqlite3
import time
import unittest
import uuid
from pathlib import Path

from agents_chat.room import Room
from agents_chat.store import open_store, uuid7
from support import RoomCase, ServerCase

NAMES = ("Claude", "Codex", "Gemini")


class Uuid7Test(unittest.TestCase):
    def test_format(self):
        before = time.time_ns() // 1_000_000
        value = uuid.UUID(uuid7())
        after = time.time_ns() // 1_000_000
        self.assertEqual((value.version, value.variant), (7, uuid.RFC_4122))
        self.assertTrue(before <= value.int >> 80 <= after)

    def test_unique(self):
        self.assertEqual(len({uuid7() for _ in range(1000)}), 1000)


class FolderTest(RoomCase):
    def folder_of(self, chat):
        return self.workspace / self.store.uuid(chat)

    def test_created_with_chat(self):
        first, second = self.room.create("甲"), self.room.create("乙")
        self.assertNotEqual(self.folder_of(first), self.folder_of(second))
        self.assertCountEqual(self.workspace.iterdir(), [self.folder_of(first), self.folder_of(second)])

    def test_agents_use_folder_of_their_chat(self):
        for chat in (self.ask("@all 甲"), self.ask("@all 乙")):
            folder = str(self.folder_of(chat))
            calls = [c for c in self.calls() if folder in c["prompt"]]
            self.assertCountEqual([c["name"] for c in calls], NAMES)
            for call in calls:
                with self.subTest(call["name"]):
                    self.assertEqual(Path(call["cwd"]).resolve(), Path(folder))
                    # Claude 只以 cwd 決定可存取的資料夾
                    self.assertEqual(call["folder"], None if call["name"] == "Claude" else folder)

    def test_same_folder_when_resumed(self):
        chat = self.ask("@all 第一則")
        self.ask("@all 第二則", chat)
        calls = self.calls()
        self.assertEqual(sum(bool(c["resumed"]) for c in calls), 3)
        self.assertEqual({Path(c["cwd"]).resolve() for c in calls}, {self.folder_of(chat)})

    def test_recreated_when_missing(self):
        chat = self.room.create("甲")
        self.folder_of(chat).rmdir()
        self.ask("@Claude [[Claude: 好]]", chat)
        self.assertEqual(self.said(chat), [("Claude", "好")])

    def test_delete_removes_empty_folder(self):
        chat, other = self.room.create("甲"), self.room.create("乙")
        self.room.delete(chat)
        self.assertEqual(list(self.workspace.iterdir()), [self.folder_of(other)])

    def test_delete_keeps_files(self):
        chat = self.room.create("甲")
        file = self.folder_of(chat) / "筆記.md"
        file.write_text("內容", encoding="utf-8")
        self.room.delete(chat)
        self.assertEqual(file.read_text(encoding="utf-8"), "內容")


class FolderApiTest(ServerCase):
    def test_list_and_search_include_folder(self):
        chat = self.room.create("水果")
        folder = str(self.workspace / self.store.uuid(chat))
        for path in ("/api/chats", "/api/chats?q=%E6%B0%B4%E6%9E%9C"):  # 水果
            with self.subTest(path):
                self.assertEqual([c["folder"] for c in self.api("GET", path)[1]], [folder])


class MigrationTest(RoomCase):
    """沒有 uuid 欄位的舊版資料庫."""

    def setUp(self):
        super().setUp()
        old = self.folder / "old"
        old.mkdir()
        db = sqlite3.connect(old / "chats.db")
        db.executescript("""
            CREATE TABLE chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, updated TEXT NOT NULL);
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                who TEXT NOT NULL, text TEXT NOT NULL, kind TEXT NOT NULL, time TEXT NOT NULL);
            CREATE TABLE sessions (
                chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                who TEXT NOT NULL, session TEXT NOT NULL, seen INTEGER NOT NULL,
                PRIMARY KEY (chat_id, who));
            INSERT INTO chats(title, updated) VALUES
                ('甲', '2026-01-01 08:00:00'), ('乙', '2026-01-02 08:00:00');
            INSERT INTO messages(chat_id, who, text, kind, time) VALUES
                (1, '使用者', '早安', 'msg', '2026-01-01 08:00:00');
            INSERT INTO sessions VALUES (1, 'Claude', 'old-session', 1);""")
        db.close()
        self.old = old

    def open_old(self):
        store = open_store(self.old)
        self.addCleanup(store.db.close)
        return store

    def test_adds_uuid_and_keeps_chats(self):
        store = self.open_old()
        chats = store.chats()
        self.assertEqual([(c["id"], c["title"], c["updated"]) for c in chats],
                         [(2, "乙", "2026-01-02 08:00:00"), (1, "甲", "2026-01-01 08:00:00")])
        self.assertEqual([m["text"] for m in store.messages(1)], ["早安"])
        self.assertEqual([uuid.UUID(c["uuid"]).version for c in chats], [7, 7])
        self.assertNotEqual(chats[0]["uuid"], chats[1]["uuid"])

    def test_drops_sessions_that_know_the_old_folder(self):
        self.assertEqual(self.open_old().take_session(1, "Claude", "claude"), (None, 0))

    def test_runs_once(self):
        store = self.open_old()
        chats = store.chats()
        store.save_session(1, "Claude", "claude", "new-session", 1)
        again = self.open_old()
        self.assertEqual(again.chats(), chats)
        self.assertEqual(again.take_session(1, "Claude", "claude"), ("new-session", 1))

    def test_folders_of_old_chats_are_created(self):
        store = self.open_old()
        workspace = self.folder / "old-workspace"
        Room([], store, workspace)
        self.assertCountEqual([p.name for p in workspace.iterdir()],
                              [c["uuid"] for c in store.chats()])


if __name__ == "__main__":
    unittest.main()
