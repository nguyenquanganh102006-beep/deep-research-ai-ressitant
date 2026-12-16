import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from src.calibration import (
    calculate_ece, calculate_mce, calculate_ova_probabilities,
    calculate_reliability_position, calculate_temperature_confidence,
)
from src.llm import answer_question


DEFINITION = (
    "ECE is a weighted average of the bins' absolute differences between "
    "accuracy and confidence, with weights proportional to sample counts."
)
QUESTION = (
    "The bins have counts 30 and 70. Their accuracies are 0.85 and 0.50, "
    "while their mean confidences are 0.65 and 0.60. What is ECE as a percentage?"
)


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "calibration.pdf"

    def write_pdf(self, *pages):
        with pymupdf.open() as document:
            for content in pages:
                page = document.new_page()
                page.insert_textbox(pymupdf.Rect(40, 40, 540, 300), content)
            document.save(self.path)

    def test_finds_pdf_definition_outside_the_retrieved_chunks(self):
        self.write_pdf("ECE results for several models", DEFINITION)
        evidence = [{"page_start": 1, "page_end": 1, "content": "Baseline results"}]
        with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as client:
            result = answer_question(QUESTION, evidence, calculation_pdf_path=self.path)
        self.assertEqual(result["calculation"], "ece")
        self.assertIn("(30 × 0.2 + 70 × 0.1) / 100 = 0.13 (13%)", result["answer"])
        self.assertEqual(result["citations"], [2])
        client.assert_not_called()

    def test_reads_explicit_percentages_in_vietnamese(self):
        self.write_pdf(DEFINITION)
        question = (
            "Số mẫu [7, 3], độ chính xác [90%, 30%], độ tin cậy trung bình [80%, 40%]. "
            "Tính ECE theo phần trăm."
        )
        self.assertIn("0.1 (10%)", calculate_ece(question, self.path)[0])

    def test_reliability_diagram_respects_axes_and_identity(self):
        question = (
            "In a reliability diagram, a bin has confidence 75% and accuracy 50%. "
            "Is it overconfident or underconfident relative to the identity line?"
        )
        self.write_pdf(
            "Reliability diagrams plot accuracy against confidence. "
            "Perfect calibration gives the identity line."
        )
        self.assertIn("phía dưới", calculate_reliability_position(question, self.path)[0])
        self.assertIn("phía trên", calculate_reliability_position(question.replace("50%", "90%"), self.path)[0])
        self.assertIn("được hiệu chuẩn đúng", calculate_reliability_position(question.replace("50%", "75%"), self.path)[0])
        self.assertIsNone(calculate_reliability_position(question.replace("50%", "150%"), self.path))
        self.write_pdf("Reliability diagrams plot confidence against accuracy. Perfect calibration gives the identity line.")
        self.assertIsNone(calculate_reliability_position(question, self.path))

    def test_defers_for_missing_data_or_a_nonstandard_request(self):
        self.write_pdf(DEFINITION)
        for question in (
            QUESTION.replace("30 and 70", "100"),
            QUESTION.replace("30 and 70", "0 and 0"),
            QUESTION.replace("0.85", "1.85"),
            "Merge both bins first. " + QUESTION,
        ):
            with self.subTest(question=question):
                self.assertIsNone(calculate_ece(question, self.path))

    def test_requires_one_page_with_the_standard_definition(self):
        self.write_pdf("ECE is a calibration statistic.")
        self.assertIsNone(calculate_ece(QUESTION, self.path))
        self.path = self.path.with_name("duplicate.pdf")
        self.write_pdf(DEFINITION, DEFINITION)
        self.assertIsNone(calculate_ece(QUESTION, self.path))

    def test_mce_uses_largest_gap_and_identifies_all_tied_bins(self):
        question = "The bins have absolute calibration gaps [8%, 0.03, 0.08]. What is MCE and which bin determines it?"
        self.write_pdf("Calibration results", "MCE is the largest absolute calibration gap across all bins.")
        answer, source = calculate_mce(question, self.path)
        self.assertIn("0.08 (8%)", answer)
        self.assertIn("1, 3", answer)
        self.assertEqual(source["page"], 2)
        self.assertIsNone(calculate_mce(question.replace("0.03", "-0.03"), self.path))
        self.assertIsNone(calculate_mce(question.replace("0.03", "1.03"), self.path))

    def test_temperature_confidence_preserves_argmax_without_overflow(self):
        question = "A model has logits [3, 1]. Under temperature scaling with T=2, what is the calibrated confidence? Does the predicted class change?"
        self.write_pdf("Temperature scaling uses a positive scalar T before applying softmax(z/T).")
        answer, _ = calculate_temperature_confidence(question, self.path)
        self.assertIn("[1.5, 0.5]", answer)
        self.assertIn("0.73105858", answer)
        tied = question.replace("[3, 1]", "[1e308, 1e308, -1e308]").replace("T=2", "T=1e-308")
        answer, _ = calculate_temperature_confidence(tied, self.path)
        self.assertIn("0.5", answer)
        self.assertIn("đồng hạng", answer)
        for temperature in ("0", "-2", "2-1", "2/3"):
            self.assertIsNone(calculate_temperature_confidence(question.replace("T=2", f"T={temperature}"), self.path))

    def test_class_scores_need_a_pdf_definition_and_nonzero_sum(self):
        question = "A one-vs-rest calibration method gives unnormalized class scores [0.2, 0.2, 0.4, 0.4]. What are the class probabilities and confidence?"
        self.write_pdf("One-vs-rest calibration reports class scores.",
                       "One-vs-rest calibration produces unnormalized class scores. Its argmax selects the class. "
                       "The prediction vector is normalized by the sum of its scores.")
        with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as client:
            result = answer_question(question, [], calculation_pdf_path=self.path)
        client.assert_not_called()
        self.assertEqual(result["calculation"], "one_vs_all_probabilities")
        self.assertEqual(result["citations"], [2])
        self.assertIn("[0.16666667, 0.16666667, 0.33333333, 0.33333333]", result["answer"])
        self.assertIn("3, 4", result["answer"])
        self.assertIsNone(calculate_ova_probabilities(question.replace("0.2, 0.2, 0.4, 0.4", "0, 0"), self.path))
        self.path = self.path.with_name("no_definition.pdf")
        self.write_pdf("One-vs-rest calibration reports the argmax of the unnormalized class scores.")
        self.assertIsNone(calculate_ova_probabilities(question, self.path))


if __name__ == "__main__":
    unittest.main()
