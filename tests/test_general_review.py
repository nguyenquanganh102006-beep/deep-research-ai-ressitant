import json
import unittest
from unittest.mock import Mock, patch

from general_qa.evidence import Region
from general_qa.review import hints, prepare, review


class ReviewTests(unittest.TestCase):
    def test_dependency_renaming(self):
        for name in ("temp", "β"):
            source = f"{name} = seed\nunused = 2\nif ok\n    total = {name} + 1\nreturn total"
            lines = hints("return value?", Region(1, (), source, "algorithm"))
            self.assertEqual(
                lines,
                [f"{name} = seed", "if ok", f"total = {name} + 1", "return total"],
            )
            self.assertFalse(hints("return?", Region(1, (), source, "passage")))

    @patch("general_qa.review.collect")
    def test_supplementary_search(self, collect):
        original = Region(1, (1, 2, 3, 4), "total population", "passage")
        extra = Region(4, (1, 2, 3, 4), "age breakdown", "passage")
        collect.return_value = [original, extra]
        draft = {
            "answer": "draft",
            "claims": [{"status": "missing", "answer": "age"}],
            "citations": [1],
            "source_index": [original.source()],
        }
        regions, payload = prepare(None, "ages?", [], draft)
        self.assertEqual(regions, [original, extra])
        self.assertEqual([x["id"] for x in payload["evidence"]], [1, 2])
        collect.assert_called_once_with(None, "ages?", [], "age")

    def test_invalid_output(self):
        client = Mock()
        res = client.chat.return_value
        res.done_reason = "stop"
        region = Region(6, (1, 1, 4, 5), "average score", "passage")
        for ids, status in (([], "unlinked"), ([2], "invalid"), ([1], "reviewed")):
            res.message.content = json.dumps(
                {
                    "claims": [
                        {
                            "answer": "No subgroup data",
                            "status": "missing",
                            "sources": ids,
                        }
                    ]
                }
            )
            result = review(client, "mock", [region], {})
            self.assertEqual(result["status"], status)
        self.assertEqual(result["citations"], [6])
        res.done_reason = "length"
        self.assertEqual(review(client, "mock", [region], {})["status"], "truncated")
