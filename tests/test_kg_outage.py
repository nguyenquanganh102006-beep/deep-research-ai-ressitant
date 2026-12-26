import unittest
from unittest.mock import patch

import httpx
from scripts import build_knowledge_graph as kg


class OutageTests(unittest.TestCase):
    @patch.object(kg.time, "sleep")
    @patch.object(kg, "extract_llm")
    def test_recover_from_cache_without_duplicates(self, extract, sleep):
        def interrupted():
            yield "cached"
            raise httpx.ReadError("offline")
        extract.side_effect = [interrupted(), ConnectionError(), iter(["cached","new"])]
        self.assertEqual(list(kg.resilient_extraction({"paper_id":"p"}, [])), ["cached","new"])
        self.assertEqual(sleep.call_count, 15)

    @patch.object(kg, "extract_llm", side_effect=ConnectionError())
    @patch.dict("os.environ", KG_PAUSE_FILE=__file__)
    def test_pause(self, extract):
        with self.assertRaises(kg.ExtractionPaused):
            list(kg.resilient_extraction({"paper_id":"p"}, []))

    def test_validation_failure_keeps_partial(self):
        def broken():
            yield "cached"
            raise ValueError("validation")
        with patch.object(kg, "extract_llm", return_value=broken()):
            out = []
            with self.assertRaises(ValueError):
                out.extend(kg.resilient_extraction({"paper_id":"p"}, []))
            self.assertEqual(out, ["cached"])
