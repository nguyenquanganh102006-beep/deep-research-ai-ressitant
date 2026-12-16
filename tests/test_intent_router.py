import json
import unittest
from unittest.mock import Mock

from src.adaptive_qa import algorithm_blocks, gather
from src.intent_router import route


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()

    def predict(self, q, mode, subjects):
        self.client.chat.return_value.message.content = json.dumps(dict(mode=mode, subjects=subjects))
        return route(q, "qwen3.5:2b", client=self.client)

    def test_no_model_for_rules(self):
        for q, expected in [("CNN là gì?", "definition"), ("Mã giả BFS là gì?", "pseudocode"),
                            ("F1 bao nhiêu?", None), ("What is the runtime of BFS?", None)]:
            self.assertEqual(route(q, "model", client=self.client), (expected, ()))
        self.client.chat.assert_not_called()

    def test_comparison_topics(self):
        q = "Đặt SVM cạnh CNN để tìm điểm chung"
        mode, hints = self.predict(q, "compare", ["svm", "CNN"])
        self.assertEqual((mode, hints), ("compare", ("SVM", "CNN")))
        self.assertEqual(self.client.chat.call_args.kwargs["model"], "qwen3.5:2b")
        search = Mock(return_value=[])
        gather(q, mode, search, hints=hints)
        search.assert_any_call("SVM")
        search.assert_any_call("CNN")

    def test_do_not_search_invented_subjects(self):
        q = "Nêu điểm yếu của bài này"
        self.assertEqual(self.predict(q, "explain", ["BERT"]), ("explain", ()))
        self.assertEqual(self.predict(q, "pseudocode", ["BERT"]), (None, ()))
        self.assertEqual(self.predict(q, "compare", ["CNN", "BERT"]), (None, ()))
        self.assertEqual(self.predict(q, "invalid", []), (None, ()))

    def test_failure_uses_lookup(self):
        self.client.chat.return_value.message.content = "{"
        self.assertEqual(route("Which GPU?", "model", client=self.client), (None, ()))
        self.client.chat.side_effect = TimeoutError()
        self.assertEqual(route("Which GPU?", "model", client=self.client), (None, ()))

    def test_named_procedure(self):
        q = "Cho xem các dòng lệnh giả để chạy BFS"
        mode, hints = self.predict(q, "pseudocode", ["BFS"])
        item = dict(content="Algorithm 1 BFS(G)\n1: init queue\n\n2: expand\n\n_variable_\n\n3: return tree\n\nProposition 2")
        block, _ = algorithm_blocks([item], "BFS")
        self.assertTrue(block.endswith("3: return tree"))
        search = Mock(side_effect=[[], [item]])
        self.assertEqual(gather(q, mode, search, hints=hints), [item])

    def test_fractional_power_in_update(self):
        from src.update_rules import focus_update_rules
        item = dict(content="Intro " * 500 + "\n**Algorithm 1** General Xyz\nm ← g\nw ← V _[−]_ [1] _[/]_ [2] m")
        hit = focus_update_rules("Công thức của Xyz", [item])[0]
        self.assertIn("^{−1/2}", hit["content"])
        self.assertNotIn("Intro", hit["content"])
        self.assertEqual(focus_update_rules("Công thức của Abc", [item]), [item])
