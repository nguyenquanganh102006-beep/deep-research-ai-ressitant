import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from src import library


class CatalogSearchTests(unittest.TestCase):
    def test_local_title_before_limit_and_shared_url(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.sqlite"
            with closing(sqlite3.connect(catalog)) as db:
                db.executescript("""
                    CREATE TABLE works(paper_id, normalized_doi, metadata_json);
                    CREATE VIRTUAL TABLE search USING fts5(paper_id, title, abstract);
                    INSERT INTO works VALUES ('arxiv:1', NULL, '{"id":1}'), ('arxiv:2', NULL, '{"id":2}');
                    INSERT INTO search VALUES ('arxiv:1','Graphs',''), ('arxiv:2','Graphs with labels','');
                """)
            with closing(sqlite3.connect(root / "search.sqlite")) as db:
                db.executescript("CREATE TABLE papers(paper_id); INSERT INTO papers VALUES ('arxiv:2');")
            with patch.object(library, "CATALOG_DB", catalog), patch.object(library, "CORPUS_INDEX", root):
                self.assertEqual(library.search_catalog("graphs", 1), [{"id": 2}])
                url = "https://arxiv.org/pdf/1v4.pdf?ref=share#page=3"
                self.assertEqual(library.search_catalog(url), [{"id": 1}])
