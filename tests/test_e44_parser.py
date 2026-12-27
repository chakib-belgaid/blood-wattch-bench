"""The diagnostic preserves source on the opening line without choosing among blocks."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from e44_parser import preserve


class Recover(unittest.TestCase):
    def test_signature_on_opening_line(self):
        src = "priv fn solve(xs: Vec<u64>) -> u64 {\n  0\n}"
        for tag in ("", "\n", "blood\n", "priv\n"):
            self.assertEqual(preserve(f"```{tag}{src}\n```"), src)
        self.assertEqual(preserve(src), src)

    def test_ambiguous_never_selected(self):
        block = "```cpp\nint x;\n```"
        self.assertIsNone(preserve(block + "\n" + block))
        self.assertIsNone(preserve("```rust\nlet a = 1;"))
