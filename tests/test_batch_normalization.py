import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from src.batch_normalization import calculate_batch_statistics, calculate_convolutional_batch_counts
from src.llm import answer_question


_TRAINING = (
    "Batch normalization sets the mini-batch mean to the arithmetic mean. "
    "The mini-batch variance is the average squared deviation from that mean. "
    "The normalized value is (x - mean) / sqrt(variance + epsilon)."
)
_TRAINING_QUESTION = "For a mini-batch B={1,5} with epsilon=5, compute the mean, variance and normalized value of x=5."
_CONVOLUTION = (
    "We jointly normalize all activations in a mini-batch, over all spatial locations. "
    "We learn one pair of parameters gamma and beta per feature map."
)
_CONVOLUTION_QUESTION = (
    "For a convolutional feature map of spatial size 2 by 5 and mini-batch size m=4, how many "
    "activation values contribute to its Batch Normalization statistics? How many gamma/beta pairs are assigned?"
)


class BatchNormalizationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "source.pdf"

    def write_pdf(self, *pages):
        with pymupdf.open() as document:
            for text in pages:
                page = document.new_page()
                page.insert_textbox(pymupdf.Rect(35, 35, 535, 300), text)
            document.save(self.path)

    def test_exact_population_variance_and_epsilon_use_the_grounded_definition(self):
        self.write_pdf("Training setup", _TRAINING)
        with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as client:
            result = answer_question(_TRAINING_QUESTION, [], calculation_pdf_path=self.path)
        client.assert_not_called()
        self.assertEqual(result["calculation"], "batch_statistics")
        self.assertIn(r"\sigma_B^2=4", result["answer"])
        self.assertIn(r"\frac{2}{\sqrt{9}}\approx 0.66666667", result["answer"])
        self.assertEqual(result["citations"], [2])

    def test_training_statistics_require_complete_inputs_and_the_population_formula(self):
        self.write_pdf(_TRAINING)
        for question in (
            _TRAINING_QUESTION.replace("epsilon=5", "epsilon=-5"),
            _TRAINING_QUESTION.replace("x=5", "x=9"),
            _TRAINING_QUESTION.replace("{1,5}", "{1,5]"),
            _TRAINING_QUESTION + " Then multiply by gamma=2.",
        ):
            self.assertIsNone(calculate_batch_statistics(question, self.path), question)
        constant = _TRAINING_QUESTION.replace("{1,5}", "{5,5}").replace("epsilon=5", "epsilon=0")
        self.assertIn("không xác định", calculate_batch_statistics(constant, self.path)[0])
        self.path = self.path.with_name("sample-variance.pdf")
        self.write_pdf(_TRAINING.replace("average squared deviation", "unbiased sample variance"))
        self.assertIsNone(calculate_batch_statistics(_TRAINING_QUESTION, self.path))

    def test_convolution_uses_both_spatial_dimensions_and_one_pair_per_map(self):
        self.write_pdf("Batch Normalization overview", _CONVOLUTION)
        answer, source = calculate_convolutional_batch_counts(_CONVOLUTION_QUESTION, self.path)
        self.assertIn(r"4\times2\times5=40", answer)
        self.assertIn("một cặp", answer)
        self.assertEqual(source["page"], 2)
        three_dimensions = _CONVOLUTION_QUESTION.replace("2 by 5", "2 x 5 x 7")
        self.assertIsNone(calculate_convolutional_batch_counts(three_dimensions, self.path))
        self.path = self.path.with_name("per-activation.pdf")
        self.write_pdf(_CONVOLUTION.replace("per feature map", "per activation"))
        self.assertIsNone(calculate_convolutional_batch_counts(_CONVOLUTION_QUESTION, self.path))


if __name__ == "__main__":
    unittest.main()
