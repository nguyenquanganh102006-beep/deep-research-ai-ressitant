import json
import os
import unittest
from unittest.mock import Mock, patch

import pymupdf

from general_qa.algorithm_box import bounded_algorithm
from general_qa.answer import ask
from general_qa.evidence import Region


class BoxTests(unittest.TestCase):
    def document(self, count=1):
        doc = pymupdf.open()
        self.addCleanup(doc.close)
        for _ in range(count):
            p = doc.new_page()
            for y in (60, 80, 145):
                p.draw_line((50, y), (330, y))
            p.insert_text((50, 74), "Algorithm 7: Scaling")
            p.insert_text((50, 100), "Input: scale s")
            p.insert_text((50, 118), "return s * x")
            p.insert_text((50, 180), "Experiments use s = 1234.")
        return doc.tobytes()

    def test_ambiguity(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "paper.pdf"
            path.write_bytes(self.document())
            q = "What does Algorithm 7 return?"
            r = bounded_algorithm(path, q)
            self.assertIn("return s", r.text)
            self.assertNotIn("1234", r.text)
            for other in (
                "Compare Algorithm 7 and 8",
                "Algorithm 7 và Table II",
                "Algorithm 70",
                "Why use Algorithm 7?",
            ):
                self.assertIsNone(bounded_algorithm(path, other))
            path.write_bytes(self.document(2))
            self.assertIsNone(bounded_algorithm(path, q))

    @patch.dict(
        os.environ, {"DEEPRESEARCH_ALGORITHM_BOX": "1", "DEEPRESEARCH_SUPPLEMENT": "1"}
    )
    def test_no_leak(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "paper.pdf"
            path.write_bytes(self.document())
            client = Mock()
            client.chat.return_value.done_reason = "stop"
            client.chat.return_value.message.content = json.dumps(
                {
                    "claims": [
                        {
                            "answer": "No numeric value",
                            "status": "missing",
                            "sources": [1],
                        }
                    ],
                    "search": "scale",
                }
            )
            first = Mock(done_reason="stop")
            first.message.content = json.dumps(
                {
                    "claims": [
                        {"answer": "1234", "status": "supported", "sources": [1]}
                    ],
                    "search": "",
                }
            )
            client.chat.side_effect = [first, client.chat.return_value]
            with patch(
                "general_qa.answer.collect",
                return_value=[
                    Region(2, (0, 0, 50, 50), "Experiments use s = 1234.", "passage")
                ],
            ):
                result = ask("Does Algorithm 7 fix scale s?", path, [], "test", client)
            self.assertEqual(client.chat.call_count, 2)
            self.assertEqual(result["algorithm_retry"]["original_pages"], [2])
            self.assertNotIn(
                "1234", client.chat.call_args.kwargs["messages"][1]["content"]
            )
            self.assertEqual(result["citations"], [1])

    @patch.dict(os.environ, {"DEEPRESEARCH_ALGORITHM_BOX": "1"})
    def test_same_page_and_invalid_first_pass(self):
        target = Region(
            1, (10, 20, 100, 80), "Algorithm 3\nInput: n\nreturn n", "algorithm"
        )
        outside = Region(1, (10, 79, 100, 95), "Other text", "passage")
        inside = Region(1, (12, 40, 90, 50), "Input: n", "algorithm")

        def reply(ids):
            response = Mock(done_reason="stop")
            response.message.content = json.dumps(
                {
                    "claims": [{"answer": "n", "status": "supported", "sources": ids}],
                    "search": "",
                }
            )
            return response

        with patch("general_qa.algorithm_box.bounded_algorithm", return_value=target):
            for source, first, reason in [
                (outside, reply([1]), "outside_algorithm"),
                (inside, reply([9]), "unknown source"),
                (inside, Mock(done_reason="length"), "generation_length"),
                (inside, reply([1]), None),
            ]:
                client = Mock()
                client.chat.side_effect = [first, reply([1])]
                with patch("general_qa.answer.collect", return_value=[source]):
                    result = ask(
                        "What does Algorithm 3 return?", None, [], "test", client
                    )
                self.assertEqual(client.chat.call_count, 2 if reason else 1)
                self.assertEqual(
                    result.get("algorithm_retry", {}).get("reason"), reason
                )
            client = Mock()
            client.chat.side_effect = [reply([9]), reply([8])]
            with patch("general_qa.answer.collect", return_value=[outside]):
                self.assertIsNone(
                    ask("What does Algorithm 3 return?", None, [], "test", client)
                )
            self.assertEqual(client.chat.call_count, 2)
