import unittest
from unittest.mock import Mock

from src.math_audit import checked_equations, complete_equations, finalize


class AuditTests(unittest.TestCase):
    def test_finish(self):
        for expr, total in [("8+7*2", 22), ("19-21", -2), (r"4 \cdot 9", 36)]:
            after = complete_equations(f"$z = {expr}$")
            self.assertEqual(after, f"$z = {expr} = {total}$")
            self.assertEqual(complete_equations(after), after)
        self.assertEqual(complete_equations("$c = O(7+9)$"), "$c = O(7+9) = O(16)$")

    def test_round(self):
        self.assertEqual(
            complete_equations(r"$7/6 \approx 1.16$"), r"$7/6 \approx 1.17$"
        )
        self.assertEqual(complete_equations("$-8/3 ≈ -2.66$"), "$-8/3 ≈ -2.67$")

    def test_ambiguous(self):
        for s in [
            "$x=3+8y$",
            "$5/0 ≈ 3.2$",
            "$2/3 ≈ 9.9$",
            "$x=1+2%$",
            "$x>=1+2$",
            "$x=2**20$",
            "x=8+9",
        ]:
            self.assertEqual(complete_equations(s), s)

    def test_check(self):
        self.assertTrue(checked_equations("$0.7 - 0.1 = 0.6$"))
        self.assertFalse(checked_equations("$2+5=7$ and $3*5=14$"))
        self.assertFalse(checked_equations("$2/0=0$"))

    def test_keep_citations(self):
        client = Mock()
        sources = [{"page": 8, "score": 4, "extended": "passage"}]
        for text in [
            "2 [Trang 7]",
            "2 [Trang 8] [Trang 7]",
            "Không đủ dữ kiện [Trang 8]",
        ]:
            self.assertIsNone(
                finalize(
                    "Compute the sum of 1 and 3",
                    None,
                    [],
                    text,
                    sources,
                    {},
                    client,
                    "model",
                    45,
                )[0]
            )
        client.chat.assert_not_called()
