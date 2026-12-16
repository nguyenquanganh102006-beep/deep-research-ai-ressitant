import json
import unittest
from unittest.mock import Mock, patch

from general_qa.answer import ask, validate
from general_qa.evidence import Region


class AnswerTests(unittest.TestCase):
    def test_bad_ids(self):
        for ids in ([0], [2], [True], [-1], []):
            with self.assertRaises(ValueError):
                validate(
                    {
                        "claims": [
                            {"answer": "yes", "status": "supported", "sources": ids}
                        ]
                    },
                    [object()],
                )

    @patch("general_qa.answer.collect")
    def test_retry(self, collect):
        a = Region(3, (1, 2, 3, 4), "methods", "passage")
        b = Region(8, (1, 2, 3, 4), "additional data", "passage")
        collect.side_effect = [[a], [a, b]]
        client = Mock()

        def answer(status, source):
            reply = Mock(done_reason="stop")
            reply.message.content = json.dumps(
                {
                    "claims": [
                        {"answer": "text", "status": status, "sources": [source]}
                    ],
                    "search": "appendix",
                }
            )
            return reply

        client.chat.side_effect = [answer("missing", 1), answer("supported", 2)]
        result = ask("Where?", None, [], "mock", client)
        self.assertEqual(result["citations"], [8])
        self.assertEqual(result["answer"], "text [Trang 8]")
        self.assertEqual(result["procedure_evidence"]["quote"], "additional data")

    @patch.dict(
        "os.environ", {"DEEPRESEARCH_GENERAL_QA": "1", "DEEPRESEARCH_MATH_REVIEW": "0"}
    )
    @patch(
        "src.llm._exact_calculation_answer", side_effect=AssertionError("specialized")
    )
    @patch(
        "src.line_search_evidence.find_line_search_setting",
        side_effect=AssertionError("specialized"),
    )
    @patch("src.llm.ollama_client")
    @patch("general_qa.answer.ask")
    def test_routing(self, ask, client, setting, exact):
        from pathlib import Path
        from src.llm import answer_question, LocalInferenceError

        paths = {
            k: Path("paper.pdf")
            for k in (
                "calculation_pdf_path",
                "procedure_pdf_path",
                "formula_pdf_path",
                "table_pdf_path",
            )
        }
        ask.return_value = {"answer": "valid"}
        self.assertEqual(
            answer_question("Explain this method", [], **paths), ask.return_value
        )
        ask.side_effect = ValueError()
        with self.assertRaises(LocalInferenceError):
            answer_question("Why?", [], **paths)
        setting.assert_not_called()
        exact.assert_not_called()
