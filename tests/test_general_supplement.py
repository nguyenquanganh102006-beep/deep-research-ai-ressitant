import unittest
from unittest.mock import patch

import pymupdf

from general_qa.supplement import search, tokens


class RetrievalTests(unittest.TestCase):
    def test_hyphens_and_numbers(self):
        self.assertEqual(
            tokens("meas-\nurement 500,000"), tokens("measurement 500.000")
        )

    def test_appendix(self):
        doc = pymupdf.open()
        for text in (
            "Overview of sampling methods and protocols.",
            "Appendix: the rotation rate was 151 rpm during sampling.",
        ):
            doc.new_page().insert_text((40, 40), text)
        raw = doc.tobytes()
        with patch("general_qa.supplement.pymupdf.open", return_value=doc):
            rows = search(None, "Sampling protocol?", "rotation rate", 1)
        self.assertEqual([r.page for r in rows], [2])
        with pymupdf.open(stream=raw, filetype="pdf") as copy:
            self.assertIn("151 rpm", copy[1].get_text(clip=rows[0].box))

    @patch.dict(
        "os.environ", {"DEEPRESEARCH_SUPPLEMENT": "1", "DEEPRESEARCH_SCOPE_AUDIT": "0"}
    )
    @patch("general_qa.supplement.search")
    @patch("general_qa.answer.collect")
    def test_one_extra_call(self, collect, search):
        import json
        from unittest.mock import Mock

        from general_qa.answer import ask
        from general_qa.evidence import Region

        collect.return_value = [Region(1, (1, 1, 12, 14), "main", "passage")]
        search.return_value = [Region(7, (1, 1, 12, 14), "appendix", "passage")]
        client = Mock()
        responses = []
        for idx in (1, 2):
            response = Mock(done_reason="stop")
            response.message.content = json.dumps(
                {
                    "claims": [
                        {"sources": [idx], "answer": "Not given", "status": "missing"}
                    ],
                    "search": "further detail",
                }
            )
            responses.append(response)
        client.chat.side_effect = responses
        answer = ask("scope?", None, [], "test", client)
        self.assertEqual(answer["citations"], [7])
        collect.assert_called_once()
        search.assert_called_once_with(None, "scope?", "further detail")
        self.assertEqual(client.chat.call_count, 2)
