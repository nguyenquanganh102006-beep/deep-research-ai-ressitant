import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.dataset_source import find_dataset_description


class DatasetSourceTests(unittest.TestCase):
    def test_scopes_absence_to_named_description_and_defers_when_license_appears(self):
        question = "What license applies to the image-caption records of SAMPLE-7M in this PDF?"
        with tempfile.TemporaryDirectory() as folder:
            usage = Path(folder) / "usage.pdf"
            licensed = Path(folder) / "licensed.pdf"
            with pymupdf.open() as document:
                document.new_page()
                page = document.new_page()
                page.insert_text((55, 95), "We train a 1.45B parameter model on SAMPLE-7M for retrieval.")
                document.save(usage)
                page = document.new_page()
                page.insert_text((55, 95), "The records are released under CC BY 4.0.")
                document.save(licensed)
            answer, source = find_dataset_description(usage, question)
            self.assertEqual(source["page"], 2)
            self.assertIn("SAMPLE-7M", answer)
            self.assertIn("[Trang 2]", answer)
            self.assertIsNone(find_dataset_description(licensed, question))
            self.assertIsNone(find_dataset_description(usage, question.replace("SAMPLE-7M", "SAMPLE-7")))
            self.assertIsNone(find_dataset_description(usage, question.replace("SAMPLE-7M", "SAMPLE-7M and SAMPLE-9M")))
