import unittest

from scripts.general_qa_report import summarize, unblind


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.samples = {
            "x": {
                "pdf": "one",
                "evidence": [2, 3],
                "A": {"answer": "a", "pages": [2], "error": False},
                "B": {"answer": "b", "pages": [2, 3], "error": False},
            }
        }
        self.keys = {"x": {"id": "q", "candidate": "A", "category": "code"}}
        self.reviews = {
            "x": {
                "A": {"score": 1, "refusal": False, "supported": True},
                "B": {"score": 0.5, "refusal": True, "supported": False},
            }
        }
        self.pred = {
            mode: {
                "q": {
                    "answer": side.lower(),
                    "citations": self.samples["x"][side]["pages"],
                    "status": "completed",
                    "pipeline_seconds": 12,
                    "ingest_seconds": 9,
                }
            }
            for mode, side in (("control", "B"), ("candidate", "A"))
        }

    def rows(self):
        return list(unblind(self.samples, self.keys, self.reviews, self.pred))

    def test_pages_and_pairing(self):
        stats = summarize(self.rows())
        self.assertEqual(stats["up"], 1)
        self.assertEqual(stats["candidate"]["full_pages"], 0)
        self.assertEqual(stats["control"]["false_refusal"], 1)
        self.assertEqual(stats["control"]["p95_seconds"], 3)
        self.samples["x"]["evidence"] = [2]
        self.assertEqual(summarize(self.rows())["candidate"]["grounded"], 1)

    def test_incomplete_or_stale(self):
        self.pred["control"]["q"]["answer"] = "changed"
        with self.assertRaises(ValueError):
            self.rows()
        self.reviews.clear()
        with self.assertRaises(ValueError):
            self.rows()

    def test_paper_weight(self):
        first = self.rows()[0]
        second = dict(
            first, paper="two", candidate=dict(first["candidate"], score=0), delta=-0.5
        )
        stats = summarize([first, first, second])
        self.assertEqual(stats["candidate"]["paper_mean"], 0.5)
        self.assertEqual(stats["improved_papers"], 1)
