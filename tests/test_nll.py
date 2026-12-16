import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from src.llm import answer_question
from src.nll import calculate_summed_nll


class SummedNLLTests(unittest.TestCase):
    def test_checks_source_aggregation_and_query_inputs(self):
        question = "True-class probabilities are [80%, .25, 1]. Calculate total NLL in nats."
        with tempfile.TemporaryDirectory() as folder:
            summed = Path(folder) / "summed.pdf"
            mean = Path(folder) / "mean.pdf"
            for path, factor in ((summed, ""), (mean, "1/n ")):
                with pymupdf.open() as document:
                    document.new_page()
                    page = document.new_page()
                    page.insert_text((55, 500), "For a classifier and n labeled samples, NLL is defined as:")
                    page.insert_text((115, 525), f"L = - {factor}X i=1 log(p(yi|xi)) (9)")
                    document.save(path)
            with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as client:
                result = answer_question(question, [{"page_start": 1, "page_end": 1}], calculation_pdf_path=summed)
            client.assert_not_called()
            self.assertEqual(result["calculation"], "summed_nll")
            self.assertEqual(result["citations"], [2])
            self.assertIn("1.60944 nats", result["answer"])
            self.assertEqual(result["formula_evidence"]["page"], 2)
            self.assertIsNone(calculate_summed_nll(question, mean))
            for unsupported in (question.replace(".25", "0"), question.replace(".25", "1.25"),
                                question.replace("total", "mean"), question.replace("nats", "bits"),
                                question.replace("True-class", "Predicted-class")):
                self.assertIsNone(calculate_summed_nll(unsupported, summed))
