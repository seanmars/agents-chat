"""建立 agents.toml 的 TUI."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agents_chat import setup
from agents_chat.agents import load_agents, read_items, write_items
from agents_chat.setup import AgentForm, ConfirmQuit, SetupApp
from textual.containers import VerticalScroll
from textual.widgets import Button, DataTable, Input, Select, Static

OPUS = {"provider": "claude", "model": "opus"}
SOL = {"provider": "codex", "model": "gpt-6-sol", "effort": "ultra", "name": "小明"}


class TempCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "agents.toml"


class WriteTest(TempCase):
    def test_reads_back_the_same_items(self):
        items = [OPUS, SOL, {"provider": "claude", "model": 'a"b\\c [x]'}]
        write_items(self.path, items)
        self.assertEqual(read_items(self.path), items)


class AppTest(TempCase):
    def start(self, *items):
        self.app = SetupApp(self.path, list(items))
        return self.app.run_test(size=(100, 40))

    def field(self, selector, kind=Select):
        return self.app.screen.query_one(selector, kind)

    def names(self):
        table = self.app.query_one(DataTable)
        return [str(table.get_row_at(row)[0]) for row in range(table.row_count)]

    async def choose(self, pilot, selector, value):
        self.field(selector).value = value
        await pilot.pause()

    async def submit(self, pilot):
        self.field("#ok", Button).press()
        await pilot.pause()

    async def test_adds_and_saves(self):
        async with self.start() as pilot:
            await pilot.press("a")
            await self.choose(pilot, "#provider", "codex")
            await self.choose(pilot, "#model", "gpt-6-sol")
            await self.choose(pilot, "#effort", "ultra")
            self.field("#name", Input).value = "小明"
            await self.submit(pilot)
            await pilot.press("a")
            await self.submit(pilot)
            await pilot.press("ctrl+s")
        agents, _ = load_agents(self.path)
        self.assertEqual([(a.name, a.provider, a.model, a.effort) for a in agents],
                         [("小明", "codex", "gpt-6-sol", "ultra"),
                          ("claude1", "claude", "fable", "medium")])
        self.assertEqual([a.name for a in self.app.return_value], ["小明", "claude1"])

    async def test_edit_shows_current_values(self):
        async with self.start(OPUS, SOL) as pilot:
            await pilot.press("down", "enter")
            self.assertEqual([self.field(s).value for s in ("#provider", "#model", "#effort")],
                             ["codex", "gpt-6-sol", "ultra"])
            self.assertEqual(self.field("#name", Input).value, "小明")
            await self.submit(pilot)
            self.assertEqual(self.app.items, [OPUS, SOL])

    async def test_effort_follows_model(self):
        async with self.start(SOL) as pilot:
            await pilot.press("e")
            await self.choose(pilot, "#model", "gpt-6.2-sol")
            self.assertEqual(self.field("#effort").value, "ultra")
            await self.choose(pilot, "#model", "gpt-6-luna")
            self.assertEqual(self.field("#effort").value, "medium")
            await self.choose(pilot, "#provider", "antigravity")
            await self.choose(pilot, "#model", "gemini-pro-orchestrator")
            self.assertTrue(self.field("#effort").disabled)
            await self.submit(pilot)
            self.assertEqual(self.app.items, [{"provider": "antigravity", "name": "小明",
                                               "model": "gemini-pro-orchestrator"}])

    async def test_unknown_model_and_effort_are_kept(self):
        item = {"provider": "claude", "model": "claude-next [x]", "effort": "new-level"}
        async with self.start(item) as pilot:
            await pilot.press("e")
            self.assertTrue(self.field("#other", Input).display)
            await self.submit(pilot)
            self.assertEqual(self.app.items, [item])
            self.assertIn("[x]", self.app.export_screenshot())  # 沒有被當成 markup

    async def test_form_shows_error_and_stays_open(self):
        async with self.start(SOL) as pilot:
            await pilot.press("a")
            for name, expected in (("有 空白", "只能使用"), ("小明", "重複"), ("all", "保留字")):
                self.field("#name", Input).value = name
                await self.submit(pilot)
                self.assertIsInstance(self.app.screen, AgentForm)
                self.assertIn(expected, str(self.field("#error", Static).content))
            await pilot.press("escape")
            self.assertEqual(self.app.items, [SOL])

    async def test_form_fits_small_terminal(self):
        self.app = SetupApp(self.path, [])
        async with self.app.run_test(size=(80, 24)) as pilot:
            await pilot.press("a")
            self.assertEqual(self.field(".dialog", VerticalScroll).max_scroll_y, 0)

    async def test_moves_and_deletes(self):
        async with self.start(OPUS, SOL) as pilot:
            await pilot.press("shift+down")
            self.assertEqual(self.names(), ["小明", "claude1"])
            await pilot.press("shift+down")  # 已經在最後
            self.assertEqual(self.names(), ["小明", "claude1"])
            await pilot.press("shift+up", "d")
            self.assertEqual(self.names(), ["小明"])

    async def test_rejects_change_that_repeats_a_default_name(self):
        items = [OPUS, {**OPUS, "name": "claude2"}, SOL]
        async with self.start(*items) as pilot:
            await pilot.press("shift+down")  # 第 2 個 claude 的預設名字會是 claude2
            self.assertEqual(self.app.items, items)

    async def test_does_not_save_empty_list(self):
        async with self.start(OPUS) as pilot:
            await pilot.press("d", "ctrl+s")
            self.assertTrue(self.app.is_running)
            self.assertFalse(self.path.exists())

    async def test_dialogs_focus_the_first_field(self):
        async with self.start(OPUS) as pilot:
            await pilot.press("a")
            self.assertEqual(self.app.focused.id, "provider")
            await pilot.press("escape", "d", "q")
            self.assertEqual(self.app.focused.id, "stay")

    async def test_quit_asks_only_after_changes(self):
        async with self.start(OPUS, SOL) as pilot:
            await pilot.press("d", "q")
            self.assertIsInstance(self.app.screen, ConfirmQuit)
            await pilot.press("escape")
            self.assertTrue(self.app.is_running)
            await pilot.press("ctrl+q")
            self.field("#leave", Button).press()
            await pilot.pause()
            self.assertFalse(self.app.is_running)
        async with self.start(OPUS) as pilot:
            await pilot.press("q")
            self.assertFalse(self.app.is_running)
        self.assertFalse(self.path.exists())


class MainTest(TempCase):
    def run_main(self, result=None):
        """執行 main, 不顯示 TUI. 回傳 (傳給 TUI 的 items, 輸出)."""
        output = io.StringIO()
        with (mock.patch.object(setup, "AGENTS_FILE", self.path),
              mock.patch.object(setup, "SetupApp") as app,
              contextlib.redirect_stdout(output)):
            app.return_value.run.return_value = result
            setup.main()
        return app.call_args.args[1], output.getvalue()

    def test_starts_empty_without_file(self):
        items, output = self.run_main()
        self.assertEqual(items, [])
        self.assertIn("沒有儲存", output)

    def test_opens_existing_file(self):
        write_items(self.path, [OPUS, SOL])
        self.assertEqual(self.run_main()[0], [OPUS, SOL])

    def test_invalid_file_is_not_changed(self):
        self.path.write_text("[[agents]", encoding="utf-8")
        with self.assertRaises(SystemExit) as stopped:
            self.run_main()
        self.assertIn("無法讀取", stopped.exception.code)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "[[agents]")

    def test_names_missing_cli(self):
        agent = mock.Mock(cli="agy", path=None)
        self.assertIn("agy", self.run_main([agent])[1])


if __name__ == "__main__":
    unittest.main()
