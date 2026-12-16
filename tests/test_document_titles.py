import tempfile
import unittest
from pathlib import Path

from src.document_titles import document_title, filename_label


class TitleTests(unittest.TestCase):
    def test_first_heading_and_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            metadata = {"filename": "draft-paper.pdf"}
            self.assertIsNone(document_title(root, metadata))
            self.assertEqual(filename_label(metadata), "draft paper")
            (root / "parsed.md").write_text(
                "<!-- Page 1 -->\n## **Example**\n### Paper\n\nAuthors", encoding="utf8")
            self.assertEqual(document_title(root, metadata), "Example Paper")
