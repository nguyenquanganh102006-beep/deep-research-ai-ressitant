import tempfile
import unittest
from pathlib import Path

import pymupdf

from general_qa.table_blocks import block_table


class TableBlocks(unittest.TestCase):
    def test_above_below_and_ambiguity(self):
        with tempfile.TemporaryDirectory() as directory:
            for caption_y in (60, 140):
                with pymupdf.open() as pdf:
                    for i in range(2):
                        page = pdf.new_page()
                        page.insert_text(
                            (40, caption_y), "TABLE IV\nScores", fontsize=9
                        )
                        page.insert_text(
                            (40, 85),
                            "Name     Score\nA        11.3\nB        22.5\nC        33.7",
                            fontname="cour",
                            fontsize=10,
                        )
                        path = Path(directory) / f"{caption_y}-{i}.pdf"
                        pdf.save(path)
                        result = block_table(path, "Bảng IV có bao nhiêu hàng?")
                        if i == 0:
                            self.assertIn("22.5", result["content"])
                            self.assertIsNone(block_table(path, "Table V"))
                            self.assertIsNone(block_table(path, "Table IV vs Table V"))
                        else:
                            self.assertIsNone(result)
