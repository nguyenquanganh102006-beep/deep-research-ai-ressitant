import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.line_search_evidence import find_line_search_setting


class LineSearchEvidenceTests(unittest.TestCase):
    def test_reads_bound_setting_and_keeps_missing_value_scoped_to_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.pdf"
            factor = "What reduction factor is used in the backtracking line search (e.g. 1/2)?"
            limit = "What is the maximum number of trials in the line search?"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((40, 60), "In line search we reduce the step size by a factor of t.")
                page = document.new_page()
                page.insert_text((40, 60), "Our backtracking experiment uses t = 0.6.")
                page.insert_text((40, 100), "The number of trials is limited to M. We set M = 8.")
                document.save(path)
            answer, regions = find_line_search_setting(path, factor)
            self.assertIn("**0.6** [Trang 1] [Trang 2]", answer)
            self.assertEqual([r["page"] for r in regions], [1, 2])
            self.assertIn("**8**", find_line_search_setting(path, limit)[0])

            missing = path.with_name("missing.pdf")
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((40, 60), "In line search we shrink the step exponentially until loss improves.")
                page.insert_text((40, 100), "We use t = 0.2 for an unrelated update.")
                document.save(missing)
            refusal, _ = find_line_search_setting(missing, factor)
            self.assertIn("chưa nêu", refusal)
            self.assertNotIn("1/2", refusal)
            self.assertIn("chưa nêu", find_line_search_setting(missing, limit)[0])
            self.assertIsNone(find_line_search_setting(missing, "When does line search end?"))


if __name__ == "__main__":
    unittest.main()
