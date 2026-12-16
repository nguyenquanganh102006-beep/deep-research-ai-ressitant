import json
import unittest
from unittest.mock import Mock, patch

import pymupdf

from general_qa.evidence import Region
from general_qa.line_reader import extract, line_solve
from scripts.general_qa_line_report import check_line, overlap


class LineTests(unittest.TestCase):
    def test_exact_boxes(self):
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((20, 30), "Alpha = 5")
        page.insert_text((20, 55), "Beta = Alpha + 1")
        page.insert_text((20, 95), "Other = 7")
        source = Region(1, (10, 10, 180, 70), "foo", "algorithm")
        with pymupdf.open(stream=doc.tobytes(), filetype="pdf") as copy:
            with patch("general_qa.line_reader.pymupdf.open", return_value=doc):
                lines = extract(None, [source, source])
            self.assertEqual([r.text for r in lines], ["Alpha = 5", "Beta = Alpha + 1"])
            self.assertTrue(all(check_line(copy, r.source()) for r in lines))
            self.assertFalse(
                check_line(copy, {**lines[1].source(), "quote": "Other = 7"})
            )
            self.assertFalse(
                overlap(lines[1].source(), [{"page": 2, "quote": lines[1].text}])
            )

    def test_bad_refs(self):
        client = Mock()
        response = client.chat.return_value
        response.done_reason = "stop"
        response.load_duration = 0
        for ids in [[], [True], [0], [2]]:
            response.message.content = json.dumps(
                {"claims": [{"sources": ids, "answer": "no", "status": "missing"}]}
            )
            result = line_solve(
                client, "mock", [object()], {"question": "ask", "lines": "[1] abc"}
            )
            self.assertEqual(result["status"], "invalid")
