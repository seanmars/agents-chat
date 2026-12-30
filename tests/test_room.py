"""發言排程, session 和停止的行為."""
import unittest
from dataclasses import replace

from support import RoomCase, wait_until


class RoundTest(RoomCase):
    def test_all_formats_reply(self):
        chat = self.ask("@all [[Claude: 甲]] [[Codex: 乙]] [[Gemini: 丙]]")
        self.assertCountEqual(self.said(chat), [("Claude", "甲"), ("Codex", "乙"), ("Gemini", "丙")])

    def test_no_mention_only_stores_message(self):
        chat = self.send("沒有點名")
        self.assertEqual([m["text"] for m in self.messages(chat)], ["沒有點名"])
        self.assertEqual(self.calls(), [])

    def test_parallel_round_does_not_see_each_other(self):
        chat = self.send("@Claude @Codex [[Claude/gate=go: 甲的看法]] [[Codex/gate=go: 乙的看法]]")
        self.wait_calls(2)  # 兩位同時執行, 都還沒有發言
        self.assertEqual(self.said(chat), [])
        self.open_gate("go")
        self.wait_idle(chat)
        for call in self.calls():
            self.assertNotIn('<msg from="Claude">', call["prompt"])
            self.assertNotIn('<msg from="Codex">', call["prompt"])

    def test_parallel_order_is_completion_order(self):
        chat = self.send("@Claude @Codex [[Claude/gate=go: 慢]] [[Codex: 快]]")
        wait_until(lambda: self.said(chat) == [("Codex", "快")], "Codex 先完成")
        self.open_gate("go")
        self.wait_idle(chat)
        self.assertEqual(self.said(chat), [("Codex", "快"), ("Claude", "慢")])

    def test_serial_round_has_one_agent(self):
        chat = self.send("@Codex @Claude [[Codex/gate=go: 先說]] [[Claude: 後說]]", parallel=False)
        self.wait_calls(1)
        self.assertEqual([c["name"] for c in self.calls()], ["Codex"])
        self.open_gate("go")
        self.wait_idle(chat)
        self.assertEqual(self.said(chat), [("Codex", "先說"), ("Claude", "後說")])
        self.assertIn('<msg from="Codex">\n先說\n</msg>', self.calls("Claude")[0]["prompt"])

    def test_error_does_not_affect_others(self):
        chat = self.ask("@Claude @Codex [[Claude/fail: 壞掉了]] [[Codex: 正常]]")
        kinds = {m["who"]: (m["kind"], m["text"]) for m in self.messages(chat)}
        self.assertEqual(kinds["Codex"], ("msg", "正常"))
        self.assertEqual(kinds["Claude"][0], "error")
        self.assertIn("壞掉了", kinds["Claude"][1])


class ChainTest(RoomCase):
    PING_PONG = "@Claude [[Claude: (at)Codex 換你]] [[Codex: (at)Claude 換你]]"

    def test_chain_stops_at_limit(self):
        chat = self.ask(self.PING_PONG, chain=3)
        self.assertEqual([who for who, _ in self.said(chat)], ["Claude", "Codex", "Claude", "Codex"])

    def test_chain_off(self):
        chat = self.ask(self.PING_PONG, chain=0)
        self.assertEqual([who for who, _ in self.said(chat)], ["Claude"])

    def test_agent_cannot_mention_itself(self):
        chat = self.ask("@Claude [[Claude: (at)Claude 我再說]]", chain=4)
        self.assertEqual(self.said(chat), [("Claude", "@Claude 我再說")])


class SessionTest(RoomCase):
    def test_resume_sends_only_new_messages(self):
        for name in ("Claude", "Codex", "Gemini"):
            with self.subTest(name):
                chat = self.ask(f"@{name} 第一則訊息")
                self.ask(f"@{name} 第二則訊息", chat)
                first, second = self.calls(name)
                self.assertIsNone(first["resumed"])
                self.assertTrue(second["resumed"])
                self.assertNotIn("第一則訊息", second["prompt"])
                self.assertNotIn(f"{name} 收到", second["prompt"])
                self.assertIn("第二則訊息", second["prompt"])

    def test_resume_includes_same_round_messages_of_others(self):
        chat = self.ask("@Claude @Codex [[Codex: 同回合的發言]]")
        self.ask("@Claude 繼續", chat)
        self.assertIn('<msg from="Codex">\n同回合的發言', self.calls("Claude")[1]["prompt"])

    def test_lost_session_resends_everything(self):
        for name in ("Claude", "Codex", "Gemini"):
            with self.subTest(name):
                chat = self.ask(f"@{name} 第一則訊息")
                self.open_gate("lost")
                self.ask(f"@{name} 第二則訊息", chat)
                (self.calls_dir / "lost").unlink()
                last = self.calls(name)[-1]
                self.assertIsNone(last["resumed"])
                self.assertIn("第一則訊息", last["prompt"])
                self.assertEqual(self.said(chat), [(name, f"{name} 收到")] * 2)

    def test_new_session_after_provider_change(self):
        chat = self.ask("@Claude 第一則訊息")
        self.room.agents["Claude"] = replace(self.room.agents["Claude"], provider="codex")
        self.ask("@Claude 第二則訊息", chat)
        last = self.calls("Claude")[-1]
        self.assertIsNone(last["resumed"])
        self.assertIn("第一則訊息", last["prompt"])

    def test_codex_gets_model_and_effort(self):
        chat = self.ask("@Codex 第一則訊息")
        self.ask("@Codex 第二則訊息", chat)
        self.assertEqual([(c["model"], c["effort"]) for c in self.calls("Codex")],
                         [("gpt-6-sol", "low")] * 2)

    def test_new_session_after_error(self):
        chat = self.ask("@Claude 第一則訊息")
        self.ask("@Claude [[Claude/fail: 壞掉了]]", chat)
        self.ask("@Claude [[Claude: 好了]]", chat)
        last = self.calls("Claude")[-1]
        self.assertIsNone(last["resumed"])
        self.assertIn("第一則訊息", last["prompt"])

    def test_new_session_after_stop(self):
        chat = self.ask("@Claude 第一則訊息")
        self.send("@Claude [[Claude/hang: 說到一半]]", chat)
        self.wait_calls(2)
        self.room.stop(chat)
        self.wait_idle(chat)
        self.ask("@Claude [[Claude: 好了]]", chat)
        last = self.calls("Claude")[-1]
        self.assertIsNone(last["resumed"])
        self.assertIn("第一則訊息", last["prompt"])


class StopTest(RoomCase):
    def test_stop_discards_unfinished(self):
        chat = self.send("@Codex @Claude [[Codex: 說完了]] [[Claude/hang: 說到一半]]")
        wait_until(lambda: self.said(chat), "Codex 完成")
        self.wait_calls(2)
        self.room.stop(chat)
        self.wait_idle(chat)
        self.assertEqual(self.said(chat), [("Codex", "說完了")])

    def test_stop_clears_queue(self):
        chat = self.send("@Claude @Codex [[Claude/hang: 說到一半]]", parallel=False)
        self.wait_calls(1)
        self.room.stop(chat)
        self.wait_idle(chat)
        self.assertEqual(self.calls("Codex"), [])

    def test_delete_while_running(self):
        chat = self.send("@Claude [[Claude/hang: 說到一半]]")
        self.wait_calls(1)
        run = self.room.runs[chat]
        self.room.delete(chat)
        wait_until(lambda: not run.active, "執行緒結束")
        self.assertEqual(self.messages(chat), [])


if __name__ == "__main__":
    unittest.main()
