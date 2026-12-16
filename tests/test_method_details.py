import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.method_details import find_reporting_detail


class ReportingDetailTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pdf = Path(folder.name) / "methods.pdf"

    def write_pdf(self, *pages):
        with pymupdf.open() as document:
            for blocks in pages:
                page = document.new_page()
                for i, block in enumerate(blocks):
                    page.insert_text((45, 60 + i * 90), block, fontsize=9)
            document.save(self.pdf)

    def test_distinguishes_sample_counts_and_keeps_an_explicit_seed(self):
        pages = (
            ["Table 2. FID results for the evaluation models."],
            ["We computed FID for Table 2 based on 80k samples."],
            ["The metrics plotted in Fig. 4 and 8 are based on 4k samples."],
        )
        question = "Does Table 2 report the seed for its 80k samples? Distinguish from Fig. 4 and 8."
        self.write_pdf(*pages)
        result = find_reporting_detail(self.pdf, question)
        self.assertIn("80k mẫu", result["answer"])
        self.assertIn("4k mẫu", result["answer"])
        self.assertEqual([part["page_start"] for part in result["related"]], [2, 3])
        self.assertIsNone(find_reporting_detail(self.pdf, question.replace("Fig. 4 and 8", "Fig. 4 and 9")))
        self.write_pdf(*pages, ["We set the random seed to 51 for the Table 2 samples."])
        result = find_reporting_detail(self.pdf, question)
        self.assertIsNone(result["answer"])
        self.assertIn("seed to 51", result["related"][-1]["content"])

    def test_overlapping_questions_are_distinct_from_training_volume(self):
        question = "How many evaluation questions overlap the training data of Aster?"
        warning = (
            "Aster was trained on 3 times more data. Train/test set leakage may affect the score,\n"
            "so we advise caution when comparing Aster with other models."
        )
        self.write_pdf([warning])
        self.assertIn("chưa nêu số câu trùng", find_reporting_detail(self.pdf, question)["answer"])
        self.write_pdf([warning], ["The measured overlap for Aster was 12%."])
        result = find_reporting_detail(self.pdf, question)
        self.assertIsNone(result["answer"])
        self.assertIn("12%", result["related"][-1]["content"])

    def test_joins_query_list_footnote_and_preserves_explicit_release(self):
        pages = (
            ["Our dataset construction uses 24,000 queries.2",
             "2The base query list comes from words in English Wikipedia plus bi-grams"],
            ["with high association, names chosen by search volume and WordNet synsets for the query list."],
        )
        question = "Where is the complete list of 24,000 queries published?"
        self.write_pdf(*pages)
        result = find_reporting_detail(self.pdf, question)
        self.assertIn("24.000", result["answer"])
        self.assertIn("synset WordNet", result["answer"])
        self.assertEqual([part["page_start"] for part in result["related"]], [1, 2])
        self.write_pdf(*pages, ["The complete query list is available in Appendix C."])
        self.assertIsNone(find_reporting_detail(self.pdf, question)["answer"])

    def test_training_hardware_is_distinct_from_reported_emissions(self):
        pages = (["RN18x8 took 7 days to train on 80 A100 GPUs."],)
        question = "What were the carbon emissions of training RN18x8?"
        self.write_pdf(*pages)
        result = find_reporting_detail(self.pdf, question)
        self.assertIn("7 ngày", result["answer"])
        self.assertIn("80 GPU A100", result["answer"])
        self.write_pdf(*pages, ["The carbon emissions of RN18x8 were 340 kg CO2e."])
        result = find_reporting_detail(self.pdf, question)
        self.assertIsNone(result["answer"])
        self.assertIn("340 kg", result["related"][-1]["content"])

    def test_first_transition_is_distinct_from_subsequent_walk_steps(self):
        pages = (
            ["After a walk just traversed edge (a, b), the transition probabilities depend on a."],
            ["graphWalk (Graph G, Start node u)\nInitialize walk to [u]\nfor step = 1 to k do\n"
             "  n = GetNeighbors(u, G)\nAppend a node to walk\nreturn walk"],
        )
        question = "Which distribution does the first step of a walk with only [u] use?"
        self.write_pdf(*pages)
        result = find_reporting_detail(self.pdf, question)
        self.assertIn("chưa nêu cách chọn", result["answer"])
        self.write_pdf(*pages, ["The first step samples uniformly among the start node's neighbors."])
        result = find_reporting_detail(self.pdf, question)
        self.assertIsNone(result["answer"])
        self.assertIn("uniformly", result["related"][-1]["content"])
