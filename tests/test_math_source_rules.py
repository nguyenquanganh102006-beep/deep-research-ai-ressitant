import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from src.math_source_rules import derive, native_answer, normalize, route


class NativeMathTests(unittest.TestCase):
    def test_head_scaling(self):
        q = "From one head to K=11 heads, how do storage and parameter counts scale? Can heads run in parallel?"
        text = "Multi-head attention scales storage and parameter requirements by K. Heads are independent and can run in parallel."
        self.assertIsNone(derive(route(q), q, text.replace("K.", "2.")))
        proof = text.replace("K. Heads", "K, heads")
        self.assertIn("11", derive(route(q), q, proof)[0])
        self.assertIsNone(derive(route(q), q.replace("one", "two"), proof))
        self.assertIsNone(
            derive(route(q), q, proof.replace("independent", "dependent"))
        )

    def test_delta(self):
        q = "Table 8 gives micro-averaged F1 scores of 0.15 for X and 0.22 for Y. Absolute increase?"
        source = "Table 8: micro-averaged F1 scores. X 0.15 Y 0.22"
        self.assertIn("0.07", derive(route(q), q, source)[0])
        for bad in [
            source.replace("micro", "macro"),
            source.replace("0.15", "0.152"),
            source.replace("Y", "not-Y"),
            source.replace("8:", "9:"),
        ]:
            self.assertIsNone(derive(route(q), q, bad))

    def test_bin(self):
        q = "Histogram binning assigns 20 binary samples to one bin, of which 7 have positive labels. Score?"
        source = "Bin-wise squared loss. Given fixed bin boundaries, take the average fraction of positive-class samples in bin A."
        self.assertIn("0.35", derive(route(q), q, source)[0])
        for bad in [q.replace("20", "0"), q.replace("7", "23")]:
            self.assertIsNone(derive(route(q), bad, source))
        self.assertIsNone(derive(route(q), q, "Squared loss"))

    def test_variance(self):
        q = "Population variance using m/(m-1) with m=3 and average is 2.5?"
        source = normalize("unbiased variance estimate Var[x] = m\nm−1 · EB[σ² B]")
        self.assertIn("15/4", derive(route(q), q, source)[0])
        self.assertIsNone(derive(route(q), q.replace("m=3", "m=1"), source))

    def test_name_and_duplicate_pages(self):
        q = "What term do the authors use for persistent channel degradation?"
        text = "Persistent channel degradation. We call this phenomenon signal decay."
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.pdf"
            with pymupdf.open() as doc:
                doc.new_page().insert_text((30, 50), text)
                doc.save(path)
                self.assertIn("signal decay", native_answer(path, q)[1])
                doc.new_page().insert_text((30, 50), text)
                other = path.with_name("other.pdf")
                doc.save(other)
                self.assertIsNone(native_answer(other, q))

    def test_bound_requires_consequence(self):
        q = "Empirical Rademacher complexity for a perfect fit to random labels?"
        self.assertEqual(route(q), "capacity_bound")
        self.assertIsNone(
            derive(
                route(q),
                q,
                "Rademacher complexity measures ability of H to fit random ±1 labels.",
            )
        )

    def test_irrelevant(self):
        self.assertIsNone(route("How large is a matrix?"))
