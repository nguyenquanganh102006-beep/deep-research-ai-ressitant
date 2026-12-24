import unittest
from io import BytesIO
from unittest.mock import patch

from src.library import download_arxiv_pdf


class CatalogPDFTests(unittest.TestCase):
    @patch("urllib.request.urlopen")
    def test_download(self, request):
        request.return_value = BytesIO(b"%PDF-1.7")
        self.assertEqual(download_arxiv_pdf("arxiv:2003.14031", 8), b"%PDF-1.7")
        self.assertEqual(request.call_args.args[0].full_url, "https://arxiv.org/pdf/2003.14031")

    @patch("urllib.request.urlopen")
    def test_invalid_identifier(self, request):
        with self.assertRaises(ValueError):
            download_arxiv_pdf("https://example.com", 50)
        request.assert_not_called()

    @patch("urllib.request.urlopen")
    def test_invalid_download(self, request):
        for payload in (b"%PDF-123456789", b"<html>"):
            request.return_value = BytesIO(payload)
            with self.assertRaises(ValueError):
                download_arxiv_pdf("arxiv:2003.14031", 8)


class BrowserTests(unittest.TestCase):
    def test_metadata_filters_and_paging(self):
        import json
        import sqlite3
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from src.library import browse_papers, publication_years

        with TemporaryDirectory() as folder, patch("src.library.CORPUS_INDEX", Path(folder)):
            db = sqlite3.connect(Path(folder) / "search.sqlite")
            db.execute("CREATE TABLE papers(paper_id TEXT, metadata_json TEXT)")
            for i in range(8):
                key = f"arxiv:2003.1403{i}"
                row = dict(paper_id=key, title="Tracking objects", publication_year=2020,
                           corpus_primary_topic="computer_vision", abstract="Video")
                db.execute("INSERT INTO papers VALUES (?,?)", (key, json.dumps(row)))
            db.commit()
            db.close()
            self.assertEqual(publication_years(True), [2020])
            count, items = browse_papers(True, "video tracking", "computer_vision", 2020, 1)
            self.assertEqual((count, len(items)), (8, 2))
            self.assertEqual(browse_papers(True, "2003.14031", "", None, 0)[0], 1)
            self.assertEqual(browse_papers(True, "", "ai_ml", None, 0)[0], 0)
