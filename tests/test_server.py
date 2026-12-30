"""HTTP 層的存取限制和靜態檔案."""
import unittest
from unittest import mock

from agents_chat.server import Server
from support import ServerCase


class AccessTest(ServerCase):
    def test_host_and_origin(self):
        own = f"127.0.0.1:{self.port}"
        for headers, allowed in [
            ({}, True),
            ({"Host": f"localhost:{self.port}"}, True),
            ({"Origin": f"http://{own}"}, True),
            ({"Host": "evil.example"}, False),
            ({"Host": "127.0.0.1:1"}, False),
            ({"Origin": "http://evil.example"}, False),
            ({"Origin": f"https://{own}"}, False),
            ({"Origin": "null"}, False),
            ({"Origin": "http://localhost:5173"}, False),
        ]:
            # 不帶 body: server 拒絕時不會讀取 body, 連線可能在讀到回應前中斷
            for method, extra in (("GET", {}), ("POST", {"Content-Type": "application/json"})):
                with self.subTest(method=method, headers=headers):
                    status, _ = self.request(method, "/api/chats", None, {**extra, **headers})
                    (self.assertNotEqual if allowed else self.assertEqual)(status, 403)

    def test_post_needs_json_content_type(self):
        for content_type in ("text/plain", "application/x-www-form-urlencoded"):
            with self.subTest(content_type):
                status, _ = self.request("POST", "/api/chats", None,
                                         {"Content-Type": content_type})
                self.assertEqual(status, 403)


class DevOriginTest(ServerCase):
    ORIGIN = "http://localhost:5173"

    def make_server(self):
        return Server(self.room, self.port, self.ORIGIN)

    def test_only_dev_origin_is_added(self):
        for headers, status in [
            ({"Origin": self.ORIGIN}, 200),
            ({"Origin": "http://localhost:5174"}, 403),
            ({"Origin": self.ORIGIN, "Host": "localhost:5173"}, 403),
        ]:
            with self.subTest(headers):
                self.assertEqual(self.request("GET", "/api/agents", None, headers)[0], status)


class StaticTest(ServerCase):
    def setUp(self):
        super().setUp()
        site = self.folder / "site"
        (site / "js").mkdir(parents=True)
        (site / "index.html").write_text("首頁", encoding="utf-8")
        (site / "js" / "app.js").write_text("app", encoding="utf-8")
        (site / "notes.txt").write_text("notes", encoding="utf-8")
        (self.folder / "secret.js").write_text("secret", encoding="utf-8")
        patch = mock.patch("agents_chat.server.FRONTEND", site)
        patch.start()
        self.addCleanup(patch.stop)

    def test_files(self):
        response = self.connect("GET", "/")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "text/html; charset=utf-8")
        self.assertEqual(response.read().decode(), "首頁")
        response = self.connect("GET", "/js/app.js")
        self.assertEqual(response.getheader("Content-Type"), "text/javascript; charset=utf-8")
        self.assertEqual(response.read(), b"app")

    def test_unknown_files(self):
        for path in ("/none.js", "/notes.txt", "/js"):
            with self.subTest(path):
                self.assertEqual(self.request("GET", path)[0], 404)

    def test_no_path_traversal(self):
        absolute = (self.folder / "secret.js").as_posix()
        for path in ("/../secret.js", "/js/../../secret.js", "/..\\secret.js",
                     "/%2e%2e/secret.js", "/" + absolute, "//" + absolute):
            with self.subTest(path):
                status, body = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"secret", body)


if __name__ == "__main__":
    unittest.main()
