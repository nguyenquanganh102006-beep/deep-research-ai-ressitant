import json
import unittest
from unittest.mock import Mock, patch

import pymupdf

from general_qa.answer import ask
from general_qa.evidence import Region
from general_qa.scope import scope_claims


class ScopeTests(unittest.TestCase):
    def test_scope(self):
        claims = [
            {"answer": "The paper does not report X.", "status": "missing"},
            {"answer": "PDF không nêu Y.", "status": "missing"},
            {"answer": "PDF không nêu Y.", "status": "supported"},
        ]
        scoped = scope_claims(claims)
        self.assertEqual(scoped[0]["answer"], "The checked excerpts do not report X.")
        self.assertEqual(scoped[1]["answer"], "Phần đã kiểm tra không nêu Y.")
        self.assertEqual(scoped[2], claims[2])

    @patch.dict("os.environ", {"DEEPRESEARCH_SCOPE_AUDIT": "1"})
    @patch("general_qa.answer.collect")
    def test_blank_page(self, collect):
        pdf = pymupdf.open()
        pdf.new_page().insert_text((40, 45), "participants")
        pdf.new_page()
        collect.return_value = [Region(1, (10, 10, 300, 80), "participants", "passage")]
        client = Mock()
        client.chat.return_value.done_reason = "stop"
        client.chat.return_value.message.content = json.dumps(
            {
                "claims": [
                    {
                        "answer": "The paper does not report ages.",
                        "status": "missing",
                        "sources": [1],
                    }
                ],
                "search": "age",
            }
        )
        with patch("general_qa.scope.pymupdf.open", return_value=pdf):
            result = ask("What ages?", None, [], "mock", client)
        self.assertEqual(result["evidence_scope"]["pages_without_text"], [2])
        self.assertEqual(result["evidence_scope"]["attempts"][1]["extra"], "age")
        self.assertIn("No text was extracted", result["answer"])
        self.assertEqual(result["citations"], [1])

    def test_conjecture(self):
        from general_qa.evidence import Region

        region = Region(1, (), "West ran the same evaluation as East.", "passage")
        missing = {
            "status": "missing",
            "sources": [1],
            "answer": "The size for West is not reported.",
        }
        head = "West was evaluated using the same procedure"
        claim = {
            "status": "supported",
            "sources": [1],
            "answer": head
            + ", suggesting it might use 240 items, but this is a conjecture.",
        }
        self.assertEqual(
            scope_claims([missing, claim], [region])[1]["answer"], head + "."
        )
        self.assertEqual(scope_claims([claim], [region]), [claim])
        hedge = Region(1, (), "West might use 240 items.", "passage")
        self.assertEqual(scope_claims([missing, claim], [hedge])[1], claim)
        vn = {
            **claim,
            "answer": "Bài báo chưa xác nhận giá trị; điều này có thể là giả định của tác giả.",
        }
        self.assertEqual(
            scope_claims([missing, vn], [region])[1]["answer"],
            "Bài báo chưa xác nhận giá trị.",
        )
