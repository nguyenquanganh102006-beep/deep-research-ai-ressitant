import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.parser import find_procedure_evidence


class ProcedureOperationTests(unittest.TestCase):
    body = (
        (55, "estimateNetwork(Graph H, Decay a, Radius b)"),
        (65, "scores = CalculateWeights(H, a, b)"),
        (65, "matrix = (H, scores)"),
        (65, "Initialize observations to Empty"),
        (65, "for trial = 1 to n do"),
        (85, "Append observation to observations"),
        (65, "model = TrainEstimator(matrix, observations)"),
        (65, "return model"),
    )
    assignments = "Which two assignments use a and b to populate the network?"
    collection = "After collecting observations, which routine fits the model?"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pdf = Path(folder.name) / "procedure.pdf"
        self.write_pdf(self.body)

    def write_pdf(self, body, copies=1):
        with pymupdf.open() as document:
            for _ in range(copies):
                page = document.new_page()
                for y, (x, line) in enumerate(body, start=5):
                    page.insert_text((x, y * 14), line, fontsize=9)
                page.insert_text((320, 84), "irrelevant = CalculateWeights(H, a, b)", fontsize=9)
            document.save(self.pdf)

    def test_links_adjacent_assignments_and_focuses_their_region(self):
        result = find_procedure_evidence(self.pdf, self.assignments, [{"page_start": 1}])

        self.assertEqual(result["operations"], ["scores = CalculateWeights(H, a, b)", "matrix = (H, scores)"])
        self.assertEqual(result["section"], "estimateNetwork")
        self.assertLess(result["bbox"][2], 320)
        self.assertLess(result["bbox"][3], 110)

    def test_keeps_the_call_arguments_and_return_after_the_append_loop(self):
        result = find_procedure_evidence(self.pdf, self.collection, [{"page_start": 1}])

        self.assertEqual(result["operations"], ["model = TrainEstimator(matrix, observations)", "return model"])
        self.assertNotIn("Append", result["content"])
        self.assertGreater(result["bbox"][1], 130)

    def test_falls_back_for_unrelated_or_ambiguous_operations(self):
        evidence = [{"page_start": 1}]
        unrelated = (*self.body[:2], (65, "matrix = (H, distances)"), *self.body[3:])
        self.write_pdf(unrelated)
        self.assertIsNone(find_procedure_evidence(self.pdf, self.assignments, evidence))
        self.assertIsNone(find_procedure_evidence(self.pdf, self.collection.replace("observations", "labels"), evidence))
        self.assertNotIn("operations", find_procedure_evidence(self.pdf, "How does estimateNetwork loop?", evidence))

        self.write_pdf(self.body, copies=2)
        evidence.append({"page_start": 2})
        self.assertIsNone(find_procedure_evidence(self.pdf, self.collection, evidence))
