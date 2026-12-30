"""JSON API."""
import unittest

from support import ServerCase, wait_until


class ApiTest(ServerCase):
    missing = ("Gemini",)

    def test_agents(self):
        self.assertEqual(self.api("GET", "/api/agents"), (200, [
            {"name": "Claude", "installed": True,
             "provider": "claude", "model": "opus", "effort": "high"},
            {"name": "Codex", "installed": True,
             "provider": "codex", "model": "gpt-6-sol", "effort": "low"},
            {"name": "Gemini", "installed": False,
             "provider": "antigravity", "model": "gemini-4-neon", "effort": "medium"}]))

    def test_create_uses_text_as_title(self):
        status, created = self.api("POST", "/api/chats", {"text": " @all 午餐  吃什麼 "})
        self.assertEqual(status, 200)
        _, (chat,) = self.api("GET", "/api/chats")
        self.assertEqual((chat["id"], chat["title"], chat["busy"], chat["last"]),
                         (created["id"], "午餐 吃什麼", False, None))
        self.assertEqual(self.api("GET", f"/api/chats/{chat['id']}"), (200, []))

    def test_bad_request(self):
        for data in ({}, {"text": "  "}, [], "text", None):
            with self.subTest(data=data):
                status, _ = self.api("POST", "/api/chats", data,
                                     {"Content-Type": "application/json"})
                self.assertEqual(status, 400)
        self.assertEqual(self.api("GET", "/api/chats"), (200, []))

    def test_list_order_last_and_busy(self):
        old = self.ask("@Codex 第一個")
        new = self.send("@Claude 第二個 [[Claude/gate=go: 好]]")
        _, chats = self.api("GET", "/api/chats")
        self.assertEqual([(c["id"], c["busy"], c["last"]) for c in chats],
                         [(new, True, 3), (old, False, 2)])
        self.assertRegex(chats[0]["updated"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.open_gate("go")
        self.wait_idle(new)
        _, chats = self.api("GET", "/api/chats")
        self.assertEqual((chats[0]["busy"], chats[0]["last"]), (False, 4))

    def test_search(self):
        chat = self.ask("@Claude 水果 [[Claude: 買 鳳梨]]")
        self.send("別的")
        _, found = self.api("GET", "/api/chats?q=%E9%B3%B3%E6%A2%A8%5D")  # 鳳梨]
        self.assertEqual([(c["id"], c["last"], c["busy"]) for c in found], [(chat, 2, False)])
        self.assertTrue(found[0]["snippet"].startswith("你:"))
        self.assertEqual(self.api("GET", "/api/chats?q=%25"), (200, []))
        self.assertEqual(len(self.api("GET", "/api/chats?q=")[1]), 2)

    def test_history_groups_replies_into_turns(self):
        chat = self.ask("@Claude @Codex 開始 [[Claude: 甲]] [[Codex/fail: 壞掉了]]", parallel=False)
        self.send("沒有點名", chat)
        self.ask("@Codex 再一次 [[Codex: 乙]]", chat)
        stored = self.messages(chat)
        status, history = self.api("GET", f"/api/chats/{chat}")
        self.assertEqual(status, 200)

        def user(i):
            return {"id": f"m{stored[i]['id']}", "role": "user",
                    "metadata": {"time": stored[i]["time"]},
                    "parts": [{"type": "text", "text": stored[i]["text"]}]}

        def reply(i, status):
            m = stored[i]
            return {"type": "data-reply", "id": f"m{m['id']}", "data": {
                "who": m["who"], "text": m["text"], "status": status,
                "message": m["id"], "time": m["time"]}}

        self.assertEqual(history, [
            user(0),
            {"id": f"turn-{stored[0]['id']}", "role": "assistant",
             "parts": [reply(1, "done"), reply(2, "error")]},
            user(3), user(4),
            {"id": f"turn-{stored[4]['id']}", "role": "assistant", "parts": [reply(5, "done")]}])

    def test_stop(self):
        chat = self.send("@Claude [[Claude/hang: 說到一半]]")
        self.wait_calls(1)
        status, _ = self.request("POST", f"/api/chats/{chat}/stop", None,
                                 {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        self.wait_idle(chat)
        self.assertEqual(self.said(chat), [])
        self.assertFalse(self.api("GET", "/api/chats")[1][0]["busy"])

    def test_delete(self):
        chat = self.send("@Claude [[Claude/hang: 說到一半]]")
        self.wait_calls(1)
        run = self.room.runs[chat]
        self.assertEqual(self.api("DELETE", f"/api/chats/{chat}")[0], 200)
        self.assertEqual(self.api("GET", "/api/chats"), (200, []))
        wait_until(lambda: not run.active, "執行緒結束")

    def test_delete_checks_host_and_origin(self):
        chat = self.send("保留")
        for headers in ({"Host": "evil.example"}, {"Origin": "http://evil.example"}):
            with self.subTest(headers):
                self.assertEqual(self.api("DELETE", f"/api/chats/{chat}", None, headers)[0], 403)
        self.assertEqual(len(self.messages(chat)), 1)

    def test_not_found(self):
        for method, path in [("GET", "/api/chats/99"), ("GET", "/api/chats/x"),
                             ("GET", "/api/chats/" + "9" * 30), ("GET", "/api/none"),
                             ("POST", "/api/chats/99"), ("DELETE", "/api/chats"),
                             ("DELETE", "/api/chats/1/stop")]:
            with self.subTest(method + path):
                self.assertEqual(self.api(method, path, {} if method == "POST" else None)[0], 404)


if __name__ == "__main__":
    unittest.main()
