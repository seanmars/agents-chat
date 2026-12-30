"""@ 點名."""
import unittest

from agents_chat.mentions import find_mentions, strip_mentions

NAMES = ["claude1", "claude1-fast", "小明", "Reviewer"]


class MentionTest(unittest.TestCase):
    def test_find(self):
        for text, expected in [
            ("@claude1 你好", ["claude1"]),
            ("@claude1-fast 你好", ["claude1-fast"]),
            ("@claude12 @claude1-x @claude", []),
            ("請@小明看一下", ["小明"]),
            ("@REVIEWER @reviewer @claude1", ["Reviewer", "claude1"]),
            ("@小明 @all", ["小明", "claude1", "claude1-fast", "Reviewer"]),
            ("@全部", NAMES),
            ("me@claude1", []),
        ]:
            with self.subTest(text):
                self.assertEqual(find_mentions(text, NAMES), expected)

    def test_strip(self):
        self.assertEqual(strip_mentions("@claude1-fast 午餐 @other", NAMES).split(), ["午餐", "@other"])


if __name__ == "__main__":
    unittest.main()
