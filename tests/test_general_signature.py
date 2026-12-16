import unittest

from general_qa.evidence import Region
from general_qa.signature import resolve_labels


class SignatureTests(unittest.TestCase):
    def test_signature(self):
        for a, b in (("x", "y"), ("α", "β")):
            r = Region(
                2,
                (),
                f"Run(Graph g = (A,B), End-point {b},\n Start node {a})\nreturn g",
                "algorithm",
            )
            q = f"What are parameters {a} and {b} in Run called?"
            self.assertEqual(
                resolve_labels(q, [r]), (r, ((a, "Start node"), (b, "End-point")))
            )
            self.assertIsNone(resolve_labels(q.replace("Run", "Other"), [r]))
            self.assertIsNone(
                resolve_labels(q, [Region(1, (), f"Run({a},{b})", "algorithm")])
            )
            self.assertIsNone(
                resolve_labels(
                    q, [r, Region(3, (), f"Run(Last {a},First {b})", "algorithm")]
                )
            )

    def test_route(self):
        from unittest.mock import patch
        from general_qa.answer import ask

        r = Region(2, (1, 2, 3, 4), "Run(Start node x, End node y)", "algorithm")
        with (
            patch.dict("os.environ", {"DEEPRESEARCH_SIGNATURE_LABELS": "1"}),
            patch("general_qa.answer.collect", return_value=[r]),
        ):
            response = ask(
                "Các tham số x và y trong Run được gọi là gì?", None, [], "mock", None
            )
        self.assertEqual(response["citations"], [2])
        self.assertEqual(response["answer"], "x = Start node, y = End node [Trang 2]")
