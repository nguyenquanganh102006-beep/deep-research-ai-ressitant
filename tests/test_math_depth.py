import unittest
from unittest.mock import Mock, patch

from src.math_depth import deepen, eligible, recover, safe_change


class TestDepth(unittest.TestCase):
    def test_matrix_order(self):
        self.assertFalse(safe_change(r"$C=Y Y^{T}$", r"$C=Y^\top Y$"))
        self.assertTrue(safe_change(r"$C=Y Y^{T}$", r"$C=Y\cdot Y^\top$"))

    def test_bounds(self):
        self.assertFalse(safe_change(r"$b\ge 7$", "b is large"))
        self.assertFalse(
            safe_change("there exists a solution", "must have exactly one")
        )
        self.assertFalse(safe_change("x", "the draft is wrong"))

    def test_checked_and_nonmath(self):
        self.assertFalse(
            eligible("What is the name of the author?", "Someone [Trang 1]")
        )
        self.assertFalse(
            eligible("Compute 6 plus 5 and explain how", "$6+5=11$ [Trang 4]")
        )
        self.assertFalse(
            recover("Compute each ratio for 1 and 2", "Sai [Trang 1] [Trang 2]")
        )

    @patch("src.math_review.windows")
    def test_grounding(self, windows):
        client = Mock()
        source = {"page": 2, "score": 5, "extended": "a square matrix"}
        windows.return_value = [source]
        response = client.chat.return_value
        response.done_reason = "stop"

        def attempt():
            return deepen(
                "Why does this matrix have full rank?",
                None,
                [],
                "Unknown",
                client,
                "model",
                42,
            )

        response.message.content = "[Trang 4] Full rank."
        self.assertIsNone(attempt())
        response.message.content = "[Trang 2] Full rank."
        self.assertEqual(attempt(), ("Full rank. [Trang 2]", source))
        response.done_reason = "length"
        self.assertIsNone(attempt())
