import unittest
from unittest.mock import Mock, patch

import pymupdf

from general_qa.evidence import Region
from general_qa.independent import inputs, linked, solve
from scripts.general_qa_independent_report import verify


class IndependentTests(unittest.TestCase):
    @patch("general_qa.independent.prepare")
    def test_isolation(self, prepare):
        prepare.return_value = (
            [],
            {"question": "Q", "draft": "wrong answer", "evidence": []},
        )
        _, payload = inputs("x", "Q", [])
        self.assertEqual(payload, {"question": "Q", "evidence": []})
        with self.assertRaises(ValueError):
            solve(Mock(), "m", [object()], dict(payload, draft="wrong answer"))

    def test_link(self):
        regions = [
            Region(1, (), "a = b + 33", "algorithm"),
            Region(2, (), "difference 11", "calculation"),
        ]
        self.assertTrue(linked({"quote": "a=b + 33", "sources": [1]}, regions))
        for quote, ids in [
            ("a=b - 33", [1]),
            ("33", [1]),
            ("difference 11", [2]),
            ("a=b+33", [2]),
        ]:
            self.assertFalse(linked({"quote": quote, "sources": ids}, regions))

    def test_reopen_region(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((25, 35), "First group")
            page.insert_text((25, 135), "Second group")
            source = Region(1, (15, 10, 150, 55), "Second group", "passage")
            record = {
                "claims": [
                    {"quote": q, "sources": [1]}
                    for q in ("Second group", "First group")
                ],
                "sources": [source.source()],
            }
            self.assertEqual(verify(pdf, record), [[], [1]])
