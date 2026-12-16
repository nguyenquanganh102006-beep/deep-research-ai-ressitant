import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from src.attention import calculate_attention_complexity, calculate_head_dimensions, calculate_leaky_attention_score
from src.llm import answer_question


class AttentionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "attention.pdf"

    def write_pdf(self, *pages):
        with pymupdf.open() as document:
            for text in pages:
                page = document.new_page()
                page.insert_textbox(pymupdf.Rect(35, 35, 540, 300), text)
            document.save(self.path)

    def test_leaky_relu_uses_the_source_slope_and_retains_the_input_sign(self):
        self.write_pdf("The attention layer uses LeakyReLU (with negative input slope a = 0.1). "
                       "The coefficient uses exp(LeakyReLU(score)).")
        question = ("If the pre-activation is -6 and the LeakyReLU slope is 0.1, "
                    "what score is passed to the exponential?")
        self.assertIn("-6 × 0.1 = -0.6", calculate_leaky_attention_score(question, self.path)[0])
        self.assertIn("giữ nguyên điểm 6", calculate_leaky_attention_score(question.replace("-6", "6"), self.path)[0])
        self.assertIsNone(calculate_leaky_attention_score(question.replace("0.1", "0.2"), self.path))

    def test_explicit_hypothesis_can_supply_slope_but_a_paper_attribution_requires_it_in_source(self):
        question = "Assume a LeakyReLU slope of 0.15 with pre-activation = -4. What score is passed to the exponential?"
        self.write_pdf("The attention coefficient is computed as:\n\nalpha = exp(LeakyReLU(score)) / sum(exp(LeakyReLU(other_scores))).")
        self.assertIn("-4 × 0.15 = -0.6", calculate_leaky_attention_score(question, self.path)[0])
        attributed = question.replace("Assume a LeakyReLU slope of", "Use the paper's LeakyReLU slope of")
        self.assertIsNone(calculate_leaky_attention_score(attributed, self.path))

    def test_final_averaging_keeps_per_head_dimension_but_concatenation_multiplies(self):
        prose = ("Concatenation gives KF' features for each node. On the final prediction layer, "
                 "we use averaging and then apply softmax.")
        question = ("For the final-layer prediction with K=7 heads, each produces two class scores. "
                    "How many scores will there be under averaging and concatenation?")
        self.write_pdf("Model overview", prose)
        with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as client:
            result = answer_question(question, [], calculation_pdf_path=self.path)
        client.assert_not_called()
        self.assertEqual(result["calculation"], "attention_head_dimensions")
        self.assertEqual(result["citations"], [2])
        self.assertIn("giữ 2 giá trị", result["answer"])
        self.assertIn("7 × 2 = 14", result["answer"])
        self.path = self.path.with_name("different-final-layer.pdf")
        self.write_pdf(prose.replace("averaging", "concatenation"))
        self.assertIsNone(calculate_head_dimensions(question, self.path))

    def test_evaluates_both_complexity_terms_and_checks_the_printed_bound(self):
        sentence = "The single attention head has time complexity O(|V| * F * F' + |E| * F')."
        question = "Evaluate the single-head complexity for |V|=20, |E|=30, F=2, and F'=3."
        self.write_pdf(sentence)
        self.assertIn("20 × 2 × 3 + 30 × 3 = 210", calculate_attention_complexity(question, self.path)[0])
        self.assertIn("20 × 2 × 3 + 0 × 3 = 120", calculate_attention_complexity(question.replace("|E|=30", "|E|=0"), self.path)[0])
        self.path = self.path.with_name("different-bound.pdf")
        self.write_pdf(sentence.replace("+ |E| * F'", "+ |E|"))
        self.assertIsNone(calculate_attention_complexity(question, self.path))


if __name__ == "__main__":
    unittest.main()
