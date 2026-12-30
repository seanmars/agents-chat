"""build 前端的指令."""
import unittest
from unittest import mock

from agents_chat import build
from agents_chat.config import ROOT


class BuildTest(unittest.TestCase):
    def run_build(self, *codes, pnpm="pnpm.cmd"):
        """執行 build, codes 是每一步的 exit code. 回傳 (執行的指令, 結束的原因)."""
        results = [mock.Mock(returncode=code) for code in codes]
        with (mock.patch.object(build.shutil, "which", return_value=pnpm),
              mock.patch.object(build.subprocess, "run", side_effect=results) as run):
            try:
                build.main()
                reason = None
            except SystemExit as stopped:
                reason = stopped.code
        return [call.args[0] for call in run.call_args_list], reason

    def test_installs_then_builds(self):
        base = ["pnpm.cmd", "--dir", str(ROOT / "frontend")]
        self.assertEqual(self.run_build(0, 0), ([[*base, "install"], [*base, "build"]], None))

    def test_stops_at_failed_step(self):
        commands, reason = self.run_build(3)
        self.assertEqual((len(commands), reason), (1, 3))

    def test_missing_pnpm(self):
        commands, reason = self.run_build(pnpm=None)
        self.assertEqual(commands, [])
        self.assertIn("pnpm", reason)


if __name__ == "__main__":
    unittest.main()
