"""對話資料夾的檔案: 上傳附件和 @ 選單的檔案列表."""
import http.client
import unittest
from unittest import mock
from urllib.parse import quote

from agents_chat.files import list_files, save_file
from support import RoomCase, ServerCase

BINARY = {"Content-Type": "application/octet-stream"}


class SaveTest(RoomCase):
    def save(self, name, data=b"x"):
        return save_file(self.workspace / "chat", name, data)

    def test_same_name_does_not_overwrite(self):
        self.assertEqual([self.save("a.png", data) for data in (b"1", b"2", b"3")],
                         ["a.png", "a-1.png", "a-2.png"])
        self.assertEqual((self.workspace / "chat" / "a.png").read_bytes(), b"1")

    def test_unsafe_names_stay_in_folder(self):
        for name, expected in [
            ("../../x.txt", "x.txt"), ("..\\..\\y.txt", "y.txt"), ("C:\\z.txt", "z.txt"),
            ("a:b.txt", "a_b.txt"), ("..", "file"), ("", "file-1"), ("NUL", "_NUL"),
            ("con.txt", "_con.txt"), ("報告 1.pdf", "報告 1.pdf"), ("長" * 300 + ".md", "長" * 80 + ".md"),
        ]:
            with self.subTest(name):
                self.assertEqual(self.save(name), expected)
        self.assertEqual([p.name for p in self.workspace.iterdir()], ["chat"])


class ListTest(RoomCase):
    def test_nested_files_without_dependencies(self):
        root = self.workspace / "chat"
        for path in ("b.md", "a.md", "docs/guide.md", ".git/config", "node_modules/x/index.js", ".env.example"):
            file = root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        self.assertEqual(list_files(root), [".env.example", "a.md", "b.md", "docs/guide.md"])
        with mock.patch("agents_chat.files.MAX_LISTED", 2):
            self.assertEqual(list_files(root), [".env.example", "a.md"])

    def test_missing_folder(self):
        self.assertEqual(list_files(self.workspace / "none"), [])


class FilesApiTest(ServerCase):
    def upload(self, chat, name, data=b"data", headers=BINARY):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        self.addCleanup(connection.close)
        connection.request("POST", f"/api/chats/{chat}/files?name={quote(name)}", data, headers)
        return connection.getresponse().status

    def test_upload_and_list(self):
        chat, other = self.room.create("甲"), self.room.create("乙")
        data = bytes(range(256))
        self.assertEqual(self.upload(chat, "圖 片.png", data), 200)
        self.assertEqual(self.api("GET", f"/api/chats/{chat}/files"), (200, ["圖 片.png"]))
        self.assertEqual(self.api("GET", f"/api/chats/{other}/files"), (200, []))
        file = self.workspace / self.store.uuid(chat) / "圖 片.png"
        self.assertEqual(file.read_bytes(), data)

    def test_empty_file(self):
        self.assertEqual(self.upload(self.room.create("甲"), "empty.txt", b""), 200)

    def test_unknown_chat(self):
        self.assertEqual(self.upload(99, "a.txt"), 404)
        self.assertEqual(self.api("GET", "/api/chats/99/files")[0], 404)

    def test_rejected(self):
        chat = self.room.create("甲")
        path = f"/api/chats/{chat}/files?name=a.txt"
        for expected, target, headers in [
            (403, path, {"Content-Type": "text/plain"}),
            (403, path, {**BINARY, "Origin": "http://evil.example"}),
            (400, f"/api/chats/{chat}/files", BINARY),
            (400, path, {**BINARY, "Content-Length": "-1"}),
            (413, path, {**BINARY, "Content-Length": str(10 ** 12)}),
        ]:
            with self.subTest(expected=expected, headers=headers):
                self.assertEqual(self.request("POST", target, None, headers)[0], expected)
        self.assertEqual(self.room.list_files(chat), [])


class FileMentionTest(RoomCase):
    def test_quoted_file_does_not_call_agent(self):
        chat = self.ask('看 @"CLAUDE.md" 和 @"docs/@Codex x.md"')
        self.assertEqual(self.said(chat), [])
        self.ask('@Claude 看 @"CLAUDE.md" [[Claude: 好]]', chat)
        self.assertEqual(self.said(chat), [("Claude", "好")])
        self.assertIn('@"CLAUDE.md"', self.calls()[0]["prompt"])


if __name__ == "__main__":
    unittest.main()
