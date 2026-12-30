"""turn 的 part: 內容, 狀態和順序."""
import unittest

from support import RoomCase, wait_until


class TurnTest(RoomCase):
    def begin(self, text, **options):
        chat = self.send(text, **options)
        return chat, self.room.runs[chat].turn

    def parts(self, turn):
        """(part ID, 狀態, 文字)."""
        with self.room.cond:
            return [(i, p["status"], p["text"]) for i, p in turn.parts.items()]

    def wait_parts(self, turn, expected):
        try:
            wait_until(lambda: self.parts(turn) == expected, "part")
        except AssertionError:
            self.assertEqual(self.parts(turn), expected)

    def test_no_mention_has_no_turn(self):
        _, turn = self.begin("沒有點名")
        self.assertIsNone(turn)

    def test_parallel(self):
        chat, turn = self.begin("@Claude @Codex [[Claude/gate=go: 甲]] [[Codex: 乙]]")
        self.assertEqual(turn.id, f"turn-{self.messages(chat)[0]['id']}")
        self.wait_parts(turn, [("1-Claude", "thinking", ""), ("2-Codex", "done", "乙")])
        self.assertFalse(turn.done)
        self.open_gate("go")
        self.wait_idle(chat)
        self.assertEqual(self.parts(turn), [("1-Claude", "done", "甲"), ("2-Codex", "done", "乙")])
        self.assertTrue(turn.done)
        self.assertIsNone(self.room.runs[chat].turn)

    def test_finished_part_matches_stored_message(self):
        chat, turn = self.begin("@Claude")
        self.wait_idle(chat)
        stored = self.messages(chat)[1]
        self.assertEqual(turn.parts["1-Claude"], {
            "who": "Claude", "text": stored["text"], "status": "done",
            "message": stored["id"], "time": stored["time"]})

    def test_serial(self):
        chat, turn = self.begin("@Claude @Codex [[Claude/gate=a: 甲]] [[Codex/gate=b: 乙]]",
                                parallel=False)
        self.wait_parts(turn, [("1-Claude", "thinking", ""), ("2-Codex", "queued", "")])
        self.open_gate("a")
        self.wait_parts(turn, [("1-Claude", "done", "甲"), ("2-Codex", "thinking", "")])
        self.open_gate("b")
        self.wait_idle(chat)
        self.assertEqual(self.parts(turn), [("1-Claude", "done", "甲"), ("2-Codex", "done", "乙")])

    def test_chain_adds_parts_to_same_turn(self):
        chat, turn = self.begin("@Claude [[Claude: (at)Codex 換你]] [[Codex: (at)Claude 換你]]",
                                chain=2)
        self.wait_idle(chat)
        self.assertEqual(self.parts(turn), [
            ("1-Claude", "done", "@Codex 換你"), ("2-Codex", "done", "@Claude 換你"),
            ("3-Claude", "done", "@Codex 換你")])

    def test_error(self):
        chat, turn = self.begin("@Claude @Codex [[Claude/fail: 壞掉了]] [[Codex: 正常]]")
        self.wait_idle(chat)
        (_, status, text), other = self.parts(turn)
        self.assertEqual(status, "error")
        self.assertIn("壞掉了", text)
        self.assertEqual(other, ("2-Codex", "done", "正常"))

    def test_streaming_text_is_cleaned_and_replaced(self):
        for name in ("Claude", "Codex", "Gemini"):
            with self.subTest(name):
                chat, turn = self.begin(f"@{name} [[{name}/draft/hang: {name}: 內容]]")
                part = f"1-{name}"
                self.wait_parts(turn, [(part, "streaming", "內容")])
                self.room.stop(chat)

    def test_stop_ends_turn(self):
        chat, turn = self.begin("@Claude [[Claude/hang: 說到一半]]")
        self.wait_parts(turn, [("1-Claude", "streaming", "說到一半")])
        self.room.stop(chat)
        self.assertTrue(turn.done)
        self.wait_idle(chat)
        self.assertEqual(self.parts(turn), [("1-Claude", "streaming", "說到一半")])

    def test_new_turn_right_after_stop(self):
        chat, old = self.begin("@Claude [[Claude/hang: 說到一半]]")
        self.wait_calls(1)
        self.room.stop(chat)
        self.send("@Codex", chat)
        turn = self.room.runs[chat].turn
        self.assertIsNot(turn, old)
        self.wait_idle(chat)
        self.assertEqual(self.parts(turn), [("1-Codex", "done", "Codex 收到")])


if __name__ == "__main__":
    unittest.main()
