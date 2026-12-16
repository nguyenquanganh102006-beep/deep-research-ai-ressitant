import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from src.llm import answer_question
from src.sigmoid import calculate_sigmoid_derivative


class SigmoidDerivativeTests(unittest.TestCase):
    def test_exact_derivative_uses_the_source_and_handles_small_nonzero_slopes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "definition.pdf"
            with pymupdf.open() as document:
                document.new_page().insert_text((72, 80), "The sigmoid is used for classification.")
                page = document.new_page()
                page.insert_text((72, 80), "The sigmoid is s(t) = 1/(1+exp(-t)).")
                document.save(path)

            question = "For the sigmoid, compute s'(40)."
            with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as client:
                result = answer_question(question, [{"page_start": 1, "page_end": 1}], calculation_pdf_path=path)
            client.assert_not_called()
            self.assertEqual(result["calculation"], "sigmoid_derivative")
            self.assertEqual(result["citations"], [2])
            self.assertEqual(result["formula_evidence"]["page"], 2)
            self.assertIn(r"4.24835\times 10^{-18}", result["answer"])
            mirrored = calculate_sigmoid_derivative(question.replace("40", "-40"), path)
            self.assertIn(r"4.24835\times 10^{-18}", mirrored[0])
            self.assertIn("0.25", calculate_sigmoid_derivative(question.replace("40", "0"), path)[0])
            for unsupported in (
                question.replace("sigmoid", "shifted sigmoid"),
                question.replace("s'(40)", "h'(40)"),
                question + " What value is s'(-40)?",
                question + " Why does the paper warn that gradients vanish?",
                "For s(t)=1/(1+exp(-2t)), compute the sigmoid derivative s'(40).",
                "For the sigmoid, use s'(t)=s(t) to estimate s'(40).",
            ):
                self.assertIsNone(calculate_sigmoid_derivative(unsupported, path), unsupported)

    def test_requires_the_standard_definition_in_the_pdf(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "different_parameterization.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((72, 80), "The sigmoid is s(t) = 1/(1+exp(-2t)).")
                page.insert_text((72, 120), "For an experiment, another function is g(x) = 1/(1+exp(-x))^2.")
                document.save(path)
            self.assertIsNone(calculate_sigmoid_derivative("For the sigmoid, calculate s'(0).", path))


if __name__ == "__main__":
    unittest.main()
