import os
import re
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from src.structured import db, ingest, parser


class WordTokenizer:
    """Exercise boundaries without downloading model files."""
    def encode(self, text, **kwargs):
        offsets = [m.span() for m in re.finditer(r"\S+",text)]
        return SimpleNamespace(offsets=offsets, ids=range(len(offsets)))


class Parsing(unittest.TestCase):
    def parse(self, text):
        return parser.structure([dict(page_number=3,markdown=text)],"arxiv:a","R",WordTokenizer())

    def test_fallback(self):
        sections,chunks = self.parse("No headings.\n\nSecond paragraph.")
        self.assertEqual(sections[0]["heading"],"")
        self.assertEqual(sections[0]["section_type"],"OTHER")
        self.assertEqual(chunks[0]["page_start"],3)
        with self.assertRaises(ValueError):
            self.parse(" \n\n")

    def test_path_formula_and_offsets(self):
        self.assertEqual(parser.heading_of("**1** **INTRODUCTION**"),(1,"1 INTRODUCTION"))
        text = "## 2 Method\n### 2.1 Objective\n$$\ny = a x\n$$\n\n## References\n[1] Smith"
        sections,chunks = self.parse(text)
        self.assertEqual(sections[1]["heading_path"],"2 Method > 2.1 Objective")
        self.assertEqual(sections[1]["parent_section_id"],sections[0]["section_id"])
        self.assertEqual(sections[1]["section_type"],"METHOD")
        self.assertEqual(sections[2]["section_type"],"REFERENCES")
        self.assertEqual(chunks[0]["content_type"],"MATH")
        for c in chunks:
            loc = c["source_locator"]
            self.assertEqual(text[loc["offset_start"]:loc["offset_end"]],c["content"])
        self.assertEqual((sections,chunks),self.parse(text))

    def test_fenced_code_and_oversized_table(self):
        fence = chr(96)*3
        table = "|x|y|\n" * 1200
        text = "# Method\n" + fence + "\n# Results\n" + fence + "\n# Results\n" + table
        sections,chunks = self.parse(text)
        self.assertEqual(len(sections),2)
        self.assertEqual(sections[-1]["content"],table)
        self.assertEqual(chunks[0]["content_type"],"CODE")
        self.assertTrue(all(c["token_count"]<=440 for c in chunks))
        self.assertEqual(chunks[-1]["content_type"],"TABLE")
        self.assertEqual(chunks[-1]["source_locator"]["block_start"],
                         chunks[1]["source_locator"]["block_start"])

    def test_revision(self):
        row = dict(title="One",source_hash="abc")
        self.assertNotEqual(ingest.revision_of(row),ingest.revision_of(dict(row,title="Two")))
        self.assertNotEqual(ingest.revision_of(row),ingest.revision_of(dict(row,source_hash="def")))
        self.assertEqual(ingest.revision_of(row),ingest.revision_of(dict(row,debug="x")))


@unittest.skipUnless(os.getenv("STRUCTURED_TEST_POSTGRES"),"opt in to disposable PostgreSQL schema")
class Staging(unittest.TestCase):
    def test_resume_and_revision_failure(self):
        from pathlib import Path
        from psycopg import sql
        schema = sql.Identifier("staging_test_" + uuid.uuid4().hex)
        with db.connect() as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
            conn.execute(sql.SQL("SET search_path TO {}").format(schema))
            try:
                for _ in range(2):
                    conn.execute(Path(db.__file__).with_name("schema.sql").read_text(encoding="utf8"))
                row = dict(next(ingest.read_rows(ingest.MANIFEST)),paper_id="upload:" + uuid.uuid4().hex)
                pid = row["paper_id"]
                def active():
                    return conn.execute("SELECT title,active_revision,status FROM papers WHERE paper_id=%s",
                                        (pid,)).fetchone()
                with patch("src.structured.search.index_revision") as index, patch.object(ingest,"cleanup"):
                    self.assertEqual(ingest.ingest_one(conn,row),"READY")
                    self.assertEqual(ingest.ingest_one(conn,row),"SKIPPED")
                    self.assertEqual(index.call_count,1)
                    prior = active()
                    changed = dict(row,title="New test title")
                    index.side_effect = RuntimeError("TEST_FAILED")
                    with self.assertRaises(RuntimeError):
                        ingest.ingest_one(conn,changed)
                    self.assertEqual(active(),prior)
                    index.side_effect = None
                    with patch.object(ingest,"read_pages",side_effect=AssertionError):
                        self.assertEqual(ingest.ingest_one(conn,changed),"READY")
                    self.assertEqual(active()["title"],changed["title"])
                    self.assertNotEqual(active()["active_revision"],prior["active_revision"])
                    self.assertEqual(conn.execute("""SELECT attempts FROM ingest_jobs
                        WHERE stage='VECTOR_INDEX' AND revision=%s""",
                        (ingest.revision_of(changed),)).fetchone()["attempts"],2)
                    orphan = dict(row,paper_id="upload:bad",source_path="data/absent-test.pdf")
                    with self.assertRaises(FileNotFoundError):
                        ingest.ingest_one(conn,orphan)
                    failed = conn.execute("SELECT status FROM papers WHERE paper_id='upload:bad'").fetchone()
                    self.assertEqual(failed["status"],"FAILED")
            finally:
                conn.rollback()
                conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(schema))
                conn.commit()
