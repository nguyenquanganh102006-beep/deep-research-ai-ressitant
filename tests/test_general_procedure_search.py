import unittest
from unittest.mock import Mock

from general_qa.evidence import Region
from general_qa.procedure_search import explain, select


class ProcedureSearchTests(unittest.TestCase):
    def setUp(self):
        self.left = Region(
            2,
            (0, 0, 200, 200),
            "Algorithm 9\nFILL-QUEUE(q)\nInitialize queue with seed\nreturn q",
            "algorithm",
        )
        self.right = Region(
            3,
            (0, 0, 200, 200),
            "Algorithm 8: SCAN(x)\nCall FILL-QUEUE(q)\nInitialize counter\nreturn x",
            "algorithm",
        )

    def test_definition_not_call(self):
        options = [self.right, self.left]
        self.assertEqual(
            select("How does FILL-QUEUE initialize q?", options), self.left
        )
        self.assertEqual(select("Khởi tạo queue với seed ra sao?", options), self.left)
        self.assertIsNone(
            select("How does FILL-QUEUE initialize q?", options + [self.left])
        )
        for q in (
            "Why use FILL-QUEUE?",
            "Table 9 FILL-QUEUE",
            "Algorithm 8 calls FILL-QUEUE",
            "Assume counter=5 in SCAN",
            "What is a queue?",
        ):
            self.assertIsNone(select(q, options))

    def test_abstain(self):
        client = Mock()
        client.chat.return_value.done_reason = "stop"
        for text in ("INSUFFICIENT", "x [Page 6]", ""):
            client.chat.return_value.message.content = text
            self.assertIsNone(explain("query", self.left, "model", client))
        client.chat.return_value.message.content = "Initialize queue with seed"
        self.assertEqual(explain("query", self.left, "model", client)["citations"], [2])

    def test_retry_only_when_source_page_is_missing(self):
        import json
        import os
        from unittest.mock import patch

        from general_qa.answer import ask

        first = Mock(done_reason="stop")
        first.message.content = json.dumps(
            {"claims": [{"answer": "Original", "status": "supported", "sources": [1]}]}
        )
        with (
            patch.dict(os.environ, {"DEEPRESEARCH_PROCEDURE_SEARCH": "1"}),
            patch("general_qa.procedure_search.locate", return_value=self.left),
        ):
            for source, new, expected in [
                (self.right, "Queue initialized", "Queue initialized"),
                (self.right, "INSUFFICIENT", "Original"),
                (self.left, "Queue initialized", "Original"),
            ]:
                client = Mock()
                second = Mock(done_reason="stop")
                second.message.content = new
                client.chat.side_effect = [first, second]
                with patch("general_qa.answer.collect", return_value=[source]):
                    result = ask(
                        "How does FILL-QUEUE initialize q?", None, [], "test", client
                    )
                self.assertTrue(result["answer"].startswith(expected))
                self.assertEqual(
                    client.chat.call_count, 1 if source == self.left else 2
                )
                self.assertEqual(
                    result["citations"],
                    [source.page if expected == "Original" else self.left.page],
                )

    def test_recover_no_regions(self):
        import os
        from unittest.mock import patch

        from general_qa.answer import ask

        client = Mock()
        client.chat.return_value.done_reason = "stop"
        client.chat.return_value.message.content = "Initialize queue"
        with (
            patch.dict(os.environ, {"DEEPRESEARCH_PROCEDURE_SEARCH": "1"}),
            patch("general_qa.procedure_search.locate", return_value=self.left),
            patch("general_qa.answer.collect", return_value=[]),
        ):
            result = ask("How does FILL-QUEUE initialize q?", None, [], "test", client)
        self.assertEqual(result["original_pages"], [])
        self.assertEqual(result["citations"], [2])

    def test_assignment_provenance(self):
        from general_qa.procedure_search import named_steps, verified_assignments

        region = Region(
            2,
            (0, 0, 120, 120),
            "Algorithm 3: SET-VALUES(x)\n1 x ← 2 // start\n2 y ← x + 4\nreturn y",
            "algorithm",
        )
        self.assertTrue(named_steps("What does SET-VALUES assign?", region))
        self.assertFalse(named_steps("What does SET assign?", region))
        self.assertEqual(len(verified_assignments("`x ← 2` and `y ← x+4`", region)), 2)
        for bad in (
            "`x ← 2` and `y ← x`",
            "`y ← x+4` then `x ← 2`",
            "`x ← 2` and `x ← 2`",
            "`x ← 2` and `y ← x-4`",
        ):
            self.assertEqual(verified_assignments(bad, region), [])
