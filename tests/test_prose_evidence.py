import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from src.llm import _format_evidence
from src.corpus.index import _ranked_definition
from src.prose_evidence import focus_definitions, named_definitions
from src.retriever import EMBEDDING_MODEL, retrieve
from src.storage import write_json


_QUESTION = "How do validation error and test error change for the noisy labels?"
_PASSAGE = ("The validation error remains low during training with noisy labels. "
            "Under heavy corruption the test error reaches 30 percent.")
_PREFIX = ("A discussion of acquisition and preprocessing for the original dataset.\n" * 14).strip()


class ProseEvidenceTests(unittest.TestCase):
    def test_corpus_definition_keeps_late_formula_and_recovers_sparse_candidate(self):
        question = "What is Absolute Prediction Gap (APG), and how does it compare with Mean Prediction Gap (MPG)?"
        text = (
            _PREFIX * 2 + "\n\nFor each bin, Absolute Prediction Gap (APG) is the largest gap.\n"
            "APG = max(gaps)\nMean Prediction Gap (MPG) is the weighted average.\nMPG = sum(weight * gap)"
        )
        names = named_definitions(question)
        self.assertEqual(names, [("Absolute Prediction Gap", "APG"), ("Mean Prediction Gap", "MPG")])
        hits, excerpt = focus_definitions(text, names)
        self.assertEqual(hits, 2)
        self.assertIn("APG = max(gaps)", excerpt)
        self.assertIn("MPG = sum(weight * gap)", excerpt)
        self.assertEqual(named_definitions("Which table mentions APG?"), [])
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE chunks (embedding_row INTEGER PRIMARY KEY, metadata_json TEXT)")
            db.executemany("INSERT INTO chunks VALUES (?, ?)", [
                (1, json.dumps({"content": "Unrelated text about samples."})),
                (2, json.dumps({"content": text})),
            ])
            row, _, found = _ranked_definition(db, question, [1], [2])
        self.assertEqual(row, 2)
        self.assertEqual(found, excerpt)

    def test_keeps_late_complete_paragraphs_and_keeps_other_sources(self):
        first = {"chunk_id": "p1", "page_start": 1, "page_end": 1, "type": "text",
                 "content": f"{_PREFIX}\n\n{_PASSAGE}"}
        second = {"chunk_id": "p2", "page_start": 2, "page_end": 2, "type": "text",
                  "content": "On the independent validation set, the experiment used 440 samples."}
        trace = []
        normal = _format_evidence([first, second], max_chars=660)
        self.assertNotIn("30 percent", normal)
        focused = _format_evidence([first, second], max_chars=660, trace=trace, prose_query=_QUESTION)
        self.assertIn(_PASSAGE, focused)
        self.assertIn("440 samples", focused)
        self.assertEqual([row["page_start"] for row in trace], [1, 2])
        self.assertTrue(trace[0]["focused_prose"])
        self.assertEqual(_format_evidence([first, second], max_chars=660, prose_query="Read Table 1."), normal)

    def test_recovers_dense_prose_without_replacing_primary_results(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            rows = [{"chunk_id": f"c{i}", "page_start": i + 1, "page_end": i + 1, "type": "text",
                     "content": _PASSAGE if i == 4 else f"Text on topic {i}."} for i in range(5)]
            write_json(directory / "chunks.json", rows)
            write_json(directory / "metadata.json", {"embedding_model": EMBEDDING_MODEL,
                                                     "embedding_fingerprint": "fixture"})
            dense = np.array([1.0, 0.3, 0.6, 0.1, 0.9], dtype=np.float32)
            np.save(directory / "embeddings.npy", np.column_stack((dense, np.sqrt(1 - dense ** 2))))
            with (patch("src.retriever.paper_dir", return_value=directory),
                  patch("src.retriever.embedding_fingerprint", return_value="fixture"),
                  patch("src.retriever.embed_query", return_value=np.array([1, 0], dtype=np.float32)),
                  patch("src.retriever.BM25Okapi") as bm25):
                bm25.return_value.get_scores.return_value = [5, 0, 4, 0, 0]
                with patch("src.retriever.PROSE_EVIDENCE", False):
                    before = retrieve("paper", _QUESTION, top_k=2, max_contexts=3)
                with patch("src.retriever.PROSE_EVIDENCE", True):
                    after = retrieve("paper", _QUESTION, top_k=2, max_contexts=3)
            self.assertEqual([row["chunk_id"] for row in before], ["c0", "c2", "c1"])
            self.assertEqual([row["chunk_id"] for row in after], ["c0", "c2", "c4"])
            self.assertTrue(after[2]["dense_recall"])


if __name__ == "__main__":
    unittest.main()
