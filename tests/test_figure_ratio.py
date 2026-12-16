import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.figure_ratio import calculate_figure_step_ratio


class FigureRatioTests(unittest.TestCase):
    def test_selects_both_named_counts_at_the_same_accuracy_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            pdf = Path(directory) / "ratios.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((80, 60), "Model\nSteps to 75%\nAtlas\n9.0 · 10^{6}\nJade\n3.0 · 10^{6}", fontsize=10)
                page.insert_text((80, 151), "Figure 2: Steps needed to reach 75% accuracy.", fontsize=10)
                page.insert_text((70, 180), "Jade needs 3 times fewer steps than Atlas.", fontsize=10)
                document.save(pdf)
            q = (
                "From Figure 2, Atlas takes 9.0 million steps and Jade takes 3.0 million steps to reach 75% accuracy. "
                "What is the ratio Atlas/Jade?"
            )

            answer, source = calculate_figure_step_ratio(q, pdf)

            self.assertIn("3.00 lần", answer)
            self.assertIn("tóm tắt mức tiết kiệm là 3 lần", answer)
            self.assertEqual(len(source["regions"]), 2)
            self.assertIsNone(calculate_figure_step_ratio(q.replace("75%", "70%"), pdf))
            self.assertIsNone(calculate_figure_step_ratio(q.replace("3.0 million", "4.0 million"), pdf))
