import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from src.llm import answer_question
from src.scaling import calculate_scaling_counts


class ScalingCountsTests(unittest.TestCase):
    def test_counts_only_source_supported_scaling_parameters(self):
        question = "For K=8 classes, ignoring bias, how many parameters do matrix scaling and vector scaling learn?"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "definitions.pdf"
            ambiguous = Path(folder) / "conflicting_definitions.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((60, 100), "Matrix scaling applies a linear transformation Wz + b to the logits.")
                page.insert_text((60, 151), "Matrix scaling grows quadratically with the number of classes.")
                page.insert_text((60, 166), "We define vector scaling so that W is restricted to be a diagonal matrix.")
                page = document.new_page()
                page.insert_text((60, 100), "Temperature scaling uses a single scalar parameter T for all classes.")
                document.save(path)
                page = document.new_page()
                page.insert_text((60, 90), "Matrix scaling applies a linear transformation Wz + b to the logits.")
                page.insert_text((60, 115), "In this setup W is symmetric.")
                page.insert_text((60, 151), "Matrix scaling grows quadratically with the number of classes.")
                page.insert_text((60, 166), "We define vector scaling so that W is restricted to be a diagonal matrix.")
                document.save(ambiguous)

            evidence = [{"page_start": 2, "page_end": 2}]
            with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as ollama:
                result = answer_question(question, evidence, calculation_pdf_path=path)
            ollama.assert_not_called()
            self.assertEqual(result["calculation"], "scaling_parameter_count")
            self.assertIn("8² = 64 hệ số", result["answer"])
            self.assertIn("8 hệ số (ma trận đường chéo", result["answer"])
            self.assertEqual(result["citations"], [1])
            self.assertEqual(len(result["formula_evidence"]["regions"]), 1)

            prompt = question.replace("matrix scaling", "temperature scaling")
            answer, source = calculate_scaling_counts(prompt, path)
            self.assertIn("1 hệ số (dùng chung cho các lớp) [Trang 2]", answer)
            self.assertEqual([region["page"] for region in source["regions"]], [2, 1])
            self.assertIsNone(calculate_scaling_counts(question, ambiguous))
            for unsupported in (question.replace("ignoring bias", "including all bias"),
                                "For K=8 classes, how many scaling parameters and biases does vector scaling learn?",
                                question.replace("K=8", "K=8.5"), question.replace("K=8", "K=-8"),
                                question.replace("parameters", "symmetric parameters"),
                                question + " Why do the methods differ?"):
                with self.subTest(unsupported=unsupported):
                    self.assertIsNone(calculate_scaling_counts(unsupported, path))
