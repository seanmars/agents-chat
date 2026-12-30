"""UI message stream."""
import json
import unittest

from support import ServerCase, wait_until


class StreamTest(ServerCase):
    def setUp(self):
        super().setUp()
        self.chat = self.api("POST", "/api/chats", {"text": "測試"})[1]["id"]
        self.path = f"/api/chats/{self.chat}/stream"

    def open(self, text, **options):
        response = self.connect("POST", self.path, {"text": text, **options})
        self.assertEqual(response.status, 200)
        return response

    def event(self, response):
        """讀取一個 SSE event. 連線結束時回傳 None."""
        line = response.readline()
        if not line:
            return None
        self.assertEqual(response.readline(), b"\n")
        data = line.decode().removeprefix("data: ").strip()
        return data if data == "[DONE]" else json.loads(data)

    def rest(self, response):
        events = []
        while (event := self.event(response)) is not None:
            events.append(event)
        return events

    def until(self, response, **expected):
        """讀到符合的 part 為止."""
        while True:
            event = self.event(response)
            self.assertNotIn(event, (None, "[DONE]"))
            data = event.get("data", {})
            if expected.items() <= data.items():
                return event

    def test_full_turn(self):
        response = self.open("@Claude @Codex [[Claude: 甲]] [[Codex: 乙]]", parallel=False)
        self.assertEqual(response.getheader("x-vercel-ai-ui-message-stream"), "v1")
        self.assertTrue(response.getheader("Content-Type").startswith("text/event-stream"))
        events = self.rest(response)
        stored = self.messages(self.chat)
        self.assertEqual(events[0], {"type": "start", "messageId": f"turn-{stored[0]['id']}"})
        self.assertEqual(events[-2:], [{"type": "finish"}, "[DONE]"])
        parts = events[1:-2]
        self.assertEqual({p["type"] for p in parts}, {"data-reply"})
        self.assertEqual([p["id"] for p in parts[:2]], ["1-Claude", "2-Codex"])
        self.assertEqual(parts[1]["data"], {"who": "Codex", "text": "", "status": "queued"})
        last = {p["id"]: p["data"] for p in parts}
        for part, message in (("1-Claude", stored[1]), ("2-Codex", stored[2])):
            self.assertEqual(last[part], {
                "who": message["who"], "text": message["text"], "status": "done",
                "message": message["id"], "time": message["time"]})
        order = [(p["id"], p["data"]["status"]) for p in parts]
        self.assertLess(order.index(("1-Claude", "done")), order.index(("2-Codex", "thinking")))

    def test_only_changed_parts_are_sent(self):
        response = self.open("@Claude @Codex [[Claude/slow: 一二三四五六七八九十]] [[Codex: 乙]]")
        parts = self.rest(response)[1:-2]
        for before, after in zip(parts, parts[1:]):
            self.assertNotEqual(before, after)
        codex = [p["data"]["status"] for p in parts if p["id"] == "2-Codex"]
        self.assertEqual(codex.count("done"), 1)
        texts = [p["data"]["text"] for p in parts if p["id"] == "1-Claude"]
        self.assertIn("一二三四", texts)
        self.assertEqual(texts[-1], "一二三四五六七八九十")

    def test_error_does_not_end_stream(self):
        events = self.rest(self.open("@Claude [[Claude/fail: 壞掉了]]"))
        self.assertEqual(events[-3]["data"]["status"], "error")
        self.assertEqual(events[-2:], [{"type": "finish"}, "[DONE]"])

    def test_no_mention(self):
        self.assertEqual(self.rest(self.open("沒有點名")), ["[DONE]"])
        self.assertEqual(len(self.messages(self.chat)), 1)

    def test_chain_is_limited(self):
        self.rest(self.open("@Claude [[Claude: (at)Codex]] [[Codex: (at)Claude]]", chain=999))
        self.assertEqual(len(self.said(self.chat)), 21)

    def test_busy(self):
        response = self.open("@Claude [[Claude/gate=go: 甲]]")
        status, _ = self.api("POST", self.path, {"text": "插話"})
        self.assertEqual(status, 409)
        self.assertEqual(len(self.messages(self.chat)), 1)
        self.open_gate("go")
        self.rest(response)
        self.assertEqual(self.rest(self.open("現在可以")), ["[DONE]"])

    def test_errors(self):
        self.assertEqual(self.api("POST", self.path, {"text": " "})[0], 400)
        self.assertEqual(self.api("POST", self.path, {"text": "x", "chain": "x"})[0], 400)
        self.assertEqual(self.api("POST", "/api/chats/99/stream", {"text": "x"})[0], 404)

    def test_resume_without_turn(self):
        self.assertEqual(self.request("GET", self.path), (204, b""))
        self.assertEqual(self.request("GET", "/api/chats/99/stream"), (204, b""))

    def test_resume_sends_current_parts(self):
        first = self.open("@Claude @Codex [[Claude/gate=go: 甲]] [[Codex: 乙]]")
        self.until(first, who="Codex", status="done")
        second = self.connect("GET", self.path)
        self.assertEqual(second.status, 200)
        start = self.event(second)
        self.assertEqual(start["messageId"], f"turn-{self.messages(self.chat)[0]['id']}")
        parts = [self.event(second), self.event(second)]
        self.assertEqual([(p["id"], p["data"]["status"]) for p in parts],
                         [("1-Claude", "thinking"), ("2-Codex", "done")])
        self.open_gate("go")
        for response in (first, second):
            events = self.rest(response)
            self.assertEqual(events[-3]["data"]["text"], "甲")
            self.assertEqual(events[-2:], [{"type": "finish"}, "[DONE]"])

    def test_stop_ends_stream(self):
        response = self.open("@Claude [[Claude/hang: 說到一半]]")
        self.until(response, text="說到一半")
        self.request("POST", f"/api/chats/{self.chat}/stop", None,
                     {"Content-Type": "application/json"})
        self.assertEqual(self.rest(response)[-2:], [{"type": "finish"}, "[DONE]"])
        self.assertEqual(self.request("GET", self.path)[0], 204)

    def test_delete_ends_stream(self):
        response = self.open("@Claude [[Claude/hang: 說到一半]]")
        self.until(response, text="說到一半")
        run = self.room.runs[self.chat]
        self.api("DELETE", f"/api/chats/{self.chat}")
        self.assertEqual(self.rest(response)[-1], "[DONE]")
        wait_until(lambda: not run.active, "執行緒結束")

    def test_agent_continues_after_disconnect(self):
        response = self.open("@Claude [[Claude/slow: 一二三四五六七八九十]]")
        self.until(response, text="一二三四")
        response.close()
        self.wait_idle(self.chat)
        self.assertEqual(self.said(self.chat), [("Claude", "一二三四五六七八九十")])


if __name__ == "__main__":
    unittest.main()
