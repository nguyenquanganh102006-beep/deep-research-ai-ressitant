import json
import sqlite3
import unittest

from src.topic_scope import matching_chunks


class TopicFilterTest(unittest.TestCase):
    def test_filter_before_limit(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE papers(paper_id TEXT, metadata_json TEXT);
            CREATE TABLE chunks(embedding_row INTEGER, paper_id TEXT, metadata_json TEXT);
            CREATE VIRTUAL TABLE search USING fts5(content);
        """)
        for i, key in enumerate(("ai_ml", "math_stats")):
            db.execute("INSERT INTO papers VALUES (?,?)", (key, json.dumps({"corpus_primary_topic": key})))
            db.execute("INSERT INTO chunks VALUES (?,?,?)", (i, key, key))
            db.execute("INSERT INTO search VALUES (?)", ("gradient " * (5-i*4),))
        for key in ("ai_ml", "math_stats"):
            self.assertEqual(matching_chunks(db, "gradient", 1, key), [(key,)])
        self.assertEqual(matching_chunks(db, "gradient", 1, "other"), [])
        self.assertEqual(len(matching_chunks(db, "gradient", 5)), 2)
