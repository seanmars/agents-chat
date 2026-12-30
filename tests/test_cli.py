"""指令列入口."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agents_chat import cli
from support import fake_agents


class MissingBuildTest(unittest.TestCase):
    def test_shows_build_command(self):
        with (tempfile.TemporaryDirectory() as temp,
              mock.patch.object(cli, "FRONTEND", Path(temp) / "dist"),
              mock.patch("sys.argv", ["server"]),
              mock.patch.object(cli, "Server") as server,
              self.assertRaises(SystemExit) as stopped):
            cli.main()
        self.assertIn("uv run build", stopped.exception.code)
        server.assert_not_called()



class ReadAgentsTest(unittest.TestCase):
    def test_missing_file_stops(self):
        with (tempfile.TemporaryDirectory() as temp,
              mock.patch.object(cli, "AGENTS_FILE", Path(temp) / "agents.toml"),
              self.assertRaises(SystemExit) as stopped):
            cli.read_agents()
        self.assertIn("agents.example.toml", stopped.exception.code)

    def test_missing_cli_stops(self):
        agents = fake_agents("unused", missing=("Codex",))
        with (mock.patch.object(cli, "load_agents", return_value=(agents, [])),
              self.assertRaises(SystemExit) as stopped):
            cli.read_agents()
        self.assertIn("no-such-agent-cli", stopped.exception.code)


if __name__ == "__main__":
    unittest.main()
