import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.procedure_explanation import find_procedure_explanation, find_stability_explanation


class ProcedureExplanationTests(unittest.TestCase):
    order = "The phases of EdgeFlow are initialization, sampling and fitting, executed sequentially."
    benefit = (
        "Cumulative weights can be precomputed and thus used for sampling in logarithmic time."
    )

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pdf = Path(folder.name) / "methods.pdf"

    def write_pdf(self, *texts):
        with pymupdf.open() as document:
            for text in texts:
                document.new_page().insert_text((50, 61), text, fontsize=9)
            document.save(self.pdf)

    def test_finds_complete_order_sentence_across_line_breaks(self):
        self.write_pdf("The model uses random weights. " + self.order.replace(
            "initialization", "\ninitialization"
        ) + "\nEach stage uses its own worker.")

        result = find_procedure_explanation(
            self.pdf, "In what order are the phases of EdgeFlow executed?", [{"page_start": 1}],
        )

        self.assertEqual(result["explanation"], "phase_order")
        self.assertEqual(result["content"], self.order)

    def test_finds_cause_and_result_for_requested_activity(self):
        self.write_pdf(self.benefit, self.benefit.replace("sampling", "search"))
        results = [{"page_start": 1}, {"page_start": 2}]
        question = "Why does EdgeFlow precompute weights before sampling?"

        evidence = find_procedure_explanation(self.pdf, question, results)

        self.assertEqual(evidence["page_start"], 1)
        self.assertEqual(evidence["content"], self.benefit)
        self.assertIsNone(find_procedure_explanation(self.pdf, question.replace("sampling", "evaluation"), results))

    def test_ambiguous_sources_and_unrelated_questions_use_regular_evidence(self):
        self.write_pdf(self.order, self.order.replace("sampling and fitting", "fitting and sampling"))
        results = [{"page_start": 1}, {"page_start": 2}]
        self.assertIsNone(find_procedure_explanation(
            self.pdf, "In what order are the phases of EdgeFlow executed?", results,
        ))
        self.assertIsNone(find_procedure_explanation(
            self.pdf, "What does EdgeFlow fit after sampling?", results,
        ))

    def test_stability_keeps_the_definition_and_its_limitations(self):
        q = "Why does uniform stability fail to capture differences in generalization?"
        paragraph = (
            "Uniform stability measures sensitivity to the replacement of a single example.\n"
            "However, it is solely a property of the algorithm and misses details of the data."
        )
        self.write_pdf(paragraph)
        result = find_stability_explanation(self.pdf, q, [{"page_start": 1}])
        self.assertIn("replacement of a single example", result["content"])
        self.assertIn("solely a property of the algorithm", result["content"])
        self.write_pdf(paragraph.split("\n")[0])
        self.assertIsNone(find_stability_explanation(self.pdf, q, [{"page_start": 1}]))
