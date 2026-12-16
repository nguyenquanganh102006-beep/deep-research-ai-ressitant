import unittest
from unittest.mock import patch

from src.llm import answer_question
from src.softmax import calculate_softmax


SOURCE = {
    "page_start": 3,
    "page_end": 3,
    "content": "Normalize across the neighbors using the softmax function: exp(x) / sum(exp(x)).",
}


class SoftmaxTests(unittest.TestCase):
    def test_logarithm_logits_produce_exact_coefficients(self):
        question = "Suppose the logits are e_i1=0, e_i2=ln(3), and e_i3=ln(2). What are the softmax coefficients?"
        answer, page = calculate_softmax(question, [SOURCE])
        self.assertIn("1 + 3 + 2 = 6", answer)
        self.assertIn("1/6, 1/2, 1/3", answer)
        self.assertEqual(page, 3)

    def test_large_real_logits_use_a_stable_normalization(self):
        question = "Tính xác suất softmax của logits [1000.0, 999, 998]."
        answer, _ = calculate_softmax(question, [SOURCE])
        self.assertIn("0.66524096, 0.24472847, 0.090030573", answer)

    def test_falls_back_for_other_requests_and_missing_provenance(self):
        question = "Given logits [0, 1], what are the softmax probabilities?"
        self.assertIsNone(calculate_softmax(question, []))
        self.assertIsNone(calculate_softmax(question, [dict(SOURCE, content="Softmax classifier")]))
        self.assertIsNone(calculate_softmax(question + " Apply temperature T=2.", [SOURCE]))
        self.assertIsNone(calculate_softmax("Is it true the probabilities from softmax of logits [0, 1] are equal?", [SOURCE]))
        self.assertIsNone(calculate_softmax("How many logits reach the softmax?", [SOURCE]))
        self.assertIsNone(calculate_softmax("For logits [0, ln(0)], find the softmax probabilities.", [SOURCE]))
        self.assertIsNone(calculate_softmax("For logits [0, 1e999], find the softmax probabilities.", [SOURCE]))
        self.assertIsNone(calculate_softmax(question, [SOURCE, dict(SOURCE, page_start=4, page_end=4)]))

    def test_answer_path_uses_the_retrieved_definition_even_with_other_images(self):
        question = "Given logits [0, 0], what are the softmax probabilities?"
        with patch("src.llm.EXACT_CALCULATION", True), patch("src.llm.ollama_client") as client:
            result = answer_question(question, [SOURCE], [(4, b"image")])
        client.assert_not_called()
        self.assertIn("1/2, 1/2", result["answer"])
        self.assertEqual(result["citations"], [3])
        self.assertEqual(result["formula_evidence"], {"page": 3})


if __name__ == "__main__":
    unittest.main()
