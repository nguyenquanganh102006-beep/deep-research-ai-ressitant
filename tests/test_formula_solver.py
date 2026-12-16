import unittest

from src.formula_solver import FORMS, calculate, family


class FormulaTests(unittest.TestCase):
    def test_normalization(self):
        q = "Normalized x=-2 with mean=2, variance=3, epsilon=1"
        self.assertTrue(
            calculate(family(q), q, FORMS["normalization"])[1].endswith("= -2")
        )

    def test_batch(self):
        q = "Population mean, variance and normalized x=4, B={2,4,6}, epsilon=0"
        self.assertTrue(
            calculate(family(q), q, FORMS["normalization"])[1].endswith("= 0")
        )

    def test_invalid_variance(self):
        for v in ("0", "-1", "1e5", "3/2"):
            q = f"Normalized x=2, mean=1, variance={v}, epsilon=0"
            self.assertIsNone(calculate(family(q), q, FORMS["normalization"]))

    def test_softmax(self):
        q = "Softmax coefficients for two neighbors with logits e_i1=ln(7), e_i2=0."
        self.assertIn("(7/8, 1/8)", calculate(family(q), q, FORMS["softmax"])[1])
        for bad in (
            q.replace("two", "three"),
            q.replace("i2", "i1"),
            q.replace("ln(7)", "ln(-1)"),
        ):
            self.assertIsNone(calculate(family(bad), bad, FORMS["softmax"]))

    def test_missing_transpose(self):
        self.assertIsNone(calculate("system", "", FORMS["system"].replace("^{T}", "")))

    def test_other(self):
        self.assertIsNone(family("What is the purpose of normalization?"))
