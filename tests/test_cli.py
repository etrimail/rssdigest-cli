import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rssdigest import main


class BadWindowTest(unittest.TestCase):
    def test_bad_since_returns_two(self):
        self.assertEqual(main(["feeds.txt", "--since", "90x"]), 2)

    def test_zero_limit_returns_two(self):
        self.assertEqual(main(["feeds.txt", "--limit", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
