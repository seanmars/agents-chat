"""agents.toml 的解析和檢查."""
import tempfile
import unittest
from pathlib import Path

from agents_chat.agents import SettingsError, load_agents
from agents_chat.agents.catalog import DEFAULT_EFFORT, MODELS

EXAMPLE = Path(__file__).resolve().parents[1] / "agents.example.toml"


def agent(provider="claude", model="opus", **more):
    lines = [f'{k} = "{v}"' for k, v in {"provider": provider, "model": model, **more}.items()]
    return "\n".join(["[[agents]]", *lines, ""])


class SettingsCase(unittest.TestCase):
    def load(self, text, encoding="utf-8"):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "agents.toml"
            path.write_text(text, encoding=encoding)
            return load_agents(path)

    def error(self, text):
        with self.assertRaises(SettingsError) as raised:
            self.load(text)
        return str(raised.exception)


class LoadTest(SettingsCase):
    def test_all_settings(self):
        (one,), warnings = self.load(agent("codex", "gpt-6.3-astra", effort="persistent", name="小明"))
        self.assertEqual((one.name, one.provider, one.model, one.effort),
                         ("小明", "codex", "gpt-6.3-astra", "persistent"))
        self.assertEqual(warnings, [])

    def test_defaults(self):
        agents, _ = self.load(agent() + agent("codex", "gpt-6-sol") + agent(name="自訂") + agent())
        self.assertEqual([a.name for a in agents], ["claude1", "codex1", "自訂", "claude3"])
        self.assertEqual({a.effort for a in agents}, {"medium"})

    def test_byte_order_mark(self):
        self.assertEqual(len(self.load(agent(), encoding="utf-8-sig")[0]), 1)

    def test_model_and_effort_in_command(self):
        for provider, model in (("claude", "sonnet"), ("antigravity", "gemini-4-neon")):
            with self.subTest(provider):
                (one,), _ = self.load(agent(provider, model, effort="high"))
                self.assertEqual(one.command[-4:], ("--model", model, "--effort", "high"))

    def test_model_without_effort(self):
        text = agent("antigravity", "gemini-pro-orchestrator")
        (one,), _ = self.load(text)
        self.assertIsNone(one.effort)
        self.assertNotIn("--effort", one.command)
        self.assertIn("不能設定 effort", self.error(text + 'effort = "low"'))

    def test_unknown_model_is_a_warning(self):
        (one,), (warning,) = self.load(agent(model="claude-next", effort="new-level"))
        self.assertEqual((one.model, one.effort), ("claude-next", "new-level"))
        self.assertIn("claude-next", warning)

    def test_example_file(self):
        agents, warnings = load_agents(EXAMPLE)
        self.assertGreater(len(agents), 1)
        self.assertEqual(warnings, [])

    def test_default_effort_fits_every_model(self):
        for provider, models in MODELS.items():
            for model, efforts in models.items():
                with self.subTest(f"{provider}/{model}"):
                    self.assertTrue(not efforts or DEFAULT_EFFORT in efforts)


class ErrorTest(SettingsCase):
    def test_missing_file(self):
        with self.assertRaisesRegex(SettingsError, "agents.example.toml"):
            load_agents(Path("no-such-folder") / "agents.toml")

    def test_invalid(self):
        for text, expected in [
            ("", "至少要有一個"),
            ("agents = []", "至少要有一個"),
            ("agents = [1]", "第 1 個"),
            ("[[agents]", "無法讀取"),
            ("[[agent]]\n", "不支援的設定"),
            (agent("gemini"), "claude, codex, antigravity"),
            ('[[agents]]\nmodel = "opus"', "provider"),
            ('[[agents]]\nprovider = "codex"', "gpt-6-sol"),
            (agent(efort="low"), "efort"),
            (agent() + "effort = 3", "effort 必須是文字"),
            (agent(effort=""), "不能是空的"),
            (agent("antigravity", "gemini-4-carbon", effort="xhigh"), "low, medium, high"),
            (agent(name="有 空白"), "只能使用"),
            (agent(name="a@b"), "只能使用"),
            (agent(name="ALL"), "保留字"),
            (agent(name="使用者"), "保留字"),
            (agent() + agent(name="x") + agent(name="X"), "第 3 個"),
            (agent(name="claude2") + agent(), "重複"),
        ]:
            with self.subTest(text):
                self.assertIn(expected, self.error(text))


if __name__ == "__main__":
    unittest.main()
