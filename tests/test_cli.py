"""指令列入口."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agents_chat import cli


class MissingBuildTest(unittest.TestCase):
    def test_shows_build_command(self):
        with (tempfile.TemporaryDirectory() as temp,
              mock.patch.object(cli, "FRONTEND", Path(temp) / "dist"),
              mock.patch("sys.argv", ["server"]),
              mock.patch.object(cli, "Server") as server,
              self.assertRaises(SystemExit) as stopped):
            cli.main()
        self.assertIn("pnpm --dir frontend build", stopped.exception.code)
        server.assert_not_called()


if __name__ == "__main__":
    unittest.main()
