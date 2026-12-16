import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pymupdf

from src.math_numeric import evaluate
from src.math_review import (
    agree,
    confirm,
    plan,
    review,
    revise,
    route,
    supported_values,
    windows,
)


class MathReviewTests(unittest.TestCase):
    def test_intent(self):
        self.assertEqual(
            route("What does Theorem 7 imply about the estimator?"), "explain"
        )
        self.assertEqual(route("Theo Bảng 8, tên mô hình là gì?"), "lookup")
        self.assertEqual(route("Tính độ chênh lệch giữa 4 và 16."), "calculate")
        self.assertEqual(route("Write Python code for 2 + 3."), "other")
        self.assertEqual(route("Derive the formula for x=2y."), "explain")

    def test_anchor_beats_reference(self):
        with TemporaryDirectory() as t:
            path = Path(t) / "source.pdf"
            with pymupdf.open() as d:
                d.new_page().insert_text(
                    (25, 90),
                    "As Table 17 reports, a high score is useful for selection.",
                )
                d.new_page().insert_text(
                    (25, 90), "Table 17: Evaluation of the candidates across datasets."
                )
                d.save(path)
            r = windows(
                path, "Which method has a high score in Table 17?", [{"page_start": 1}]
            )
            self.assertEqual(r[0]["page"], 2)
            self.assertTrue(r[0]["explicit"])

    def test_generic_numeric(self):
        self.assertEqual(str(evaluate("max(3,7)+sqrt(81)-2**3")), "8")
        self.assertEqual(str(evaluate("ln(exp(2)) / 7")), "2/7")
        self.assertEqual(str(evaluate("-0.2 + (3/10)")), "1/10")

    def test_invalid(self):
        for s in [
            "open('x')",
            "x",
            "a.b",
            "(3**9)**8",
            "[1]",
            "1/0",
            "sqrt(-1)",
            "exp(1000)",
            "1**50000",
        ]:
            with self.subTest(expr=s), self.assertRaises(ValueError):
                evaluate(s)

    def test_values(self):
        self.assertTrue(supported_values(r"$\frac{5}{8}$ và 0,75", [0.625, 0.75]))
        self.assertFalse(supported_values("0,3 [Trang 9]", [9]))
        self.assertFalse(supported_values("Số lần là 14", [1]))

    def test_no_blind_vote(self):
        a = {"status": "ok", "values": [2, 3]}
        b = {"status": "ok", "values": [3, 2]}
        self.assertFalse(agree(a, b))
        with patch("src.math_review.plan", side_effect=[b, {"status": "missing"}]):
            self.assertEqual(confirm(a, "", [], None, "", 1, "")["status"], "disagree")

    def test_obvious_non_math(self):
        self.assertIsNone(
            review("Who authored this paper?", None, [], {}, None, "", 1, None)[
                "revision"
            ]
        )

    def test_reject_bad_model_response(self):
        client = Mock()
        client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content='{"missing":false,"expressions":["var"]}'),
            total_duration=1,
        )
        self.assertEqual(
            plan("q", [{"text": "x"}], client, "", 1)["status"], "rejected"
        )

    def test_cannot_invent_citation(self):
        client = Mock()
        client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content="Kết quả là 8 [Trang 17]"),
            done_reason="stop",
        )
        result = revise(
            "Explain the gradient",
            [{"page": 3, "extended": "some source", "score": 4, "explicit": False}],
            {"answer": "Không có thông tin", "citations": [3]},
            {"status": "skip"},
            client,
            "",
            45,
        )
        self.assertIsNone(result)

    def test_app_integration(self):
        from src import llm

        response = SimpleNamespace(
            message=SimpleNamespace(content="Bản cũ [Trang 1]"),
            done_reason="stop",
            total_duration=10,
            prompt_eval_count=20,
            eval_count=1,
        )
        result = {
            "revision": "Kết quả 12 [Trang 3]",
            "route": "calculate",
            "result": {"status": "ok"},
            "elapsed": 1,
            "sources": [{"page": 3, "extended": "example"}],
        }
        evidence = [
            {
                "page_start": 1,
                "page_end": 1,
                "chunk_id": "abc",
                "content": "A short source",
            }
        ]
        with (
            patch.dict(os.environ, DEEPRESEARCH_MATH_REVIEW="1"),
            patch.object(llm, "EXACT_CALCULATION", True),
            patch.object(
                llm,
                "_exact_calculation_answer",
                side_effect=AssertionError("Unexpected specialist call"),
            ),
            patch.object(
                llm, "_chat_with_context_retry", return_value=(response, False)
            ),
            patch("src.math_review.review", return_value=result) as reviewer,
        ):
            answer = llm.answer_question(
                "Compute 3*4", evidence, calculation_pdf_path=Path("doc.pdf")
            )
            self.assertEqual(answer["citations"], [3])
            self.assertEqual(answer["evidence_pages"], [3])
            self.assertEqual(answer["answer"], result["revision"])
            reviewer.side_effect = TimeoutError()
            retained = llm.answer_question(
                "Compute 3*4", evidence, calculation_pdf_path=Path("doc.pdf")
            )
            self.assertEqual(retained["answer"], "Bản cũ [Trang 1]")
            reviewer.reset_mock()
            llm.answer_question(
                "Compute 3*4",
                evidence,
                citation_unit="source",
                calculation_pdf_path=Path("doc.pdf"),
            )
            reviewer.assert_not_called()

    def test_independent_guard(self):
        from src.math_review import retry_numeric

        source = [{"page": 3, "score": 9, "explicit": True}]
        draft = {"answer": "A pair of measurements", "citations": [3]}
        for status in ["missing", "disagree", "skip"]:
            self.assertFalse(
                retry_numeric("Compute 6/4", draft, source, {"status": status})
            )
        self.assertFalse(
            retry_numeric(
                "Compute with unknown denominator",
                draft,
                source,
                {"status": "rejected"},
            )
        )
        self.assertTrue(
            retry_numeric("Compute 6/4", draft, source, {"status": "rejected"})
        )

    def test_agreement_keeps_order(self):
        a = {"status": "ok", "values": [0.2, 0.8]}
        b = {"status": "ok", "values": [0.8, 0.2]}
        with patch("src.math_review.plan", side_effect=[b, b]):
            self.assertEqual(confirm(a, "", [], None, "", 1, "")["values"], [0.8, 0.2])

    def test_rejected_output_is_not_reported_as_sympy(self):
        from src.math_review import independent_solution

        client = Mock()
        client.chat.return_value = SimpleNamespace(
            done_reason="length", message=SimpleNamespace(content="kết quả 12")
        )
        self.assertIsNone(
            independent_solution("Compute 3*4", {"extended": ""}, client, "", 1)
        )
