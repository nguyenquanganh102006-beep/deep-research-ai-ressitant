import unittest

from general_qa.attribution import focus_missing
from general_qa.evidence import Region


class AttributionTests(unittest.TestCase):
    def test_entity_scope(self):
        for query, quote in [
            ("What was the cost for model X?", "Cost for Y was 63 USD."),
            ("Chi phí của mô hình X?", "Chi phí của Y là 63 USD."),
        ]:
            claims = [
                {"status": "missing", "answer": "X unknown", "sources": [1]},
                {"status": "supported", "answer": "Y 63 USD", "sources": [1]},
            ]

            def apply(q, text, claims=claims):
                return focus_missing(
                    q, claims, [Region(1, (0, 0, 1, 1), text, "passage")]
                )

            evidence = quote + "\nX tested."
            self.assertEqual(apply(query, evidence), claims[:1])
            self.assertEqual(apply(query, evidence + "\nX 63 USD"), claims)
            self.assertEqual(apply(query, quote), claims)
            self.assertEqual(apply(query.replace("X", "Y and X"), evidence), claims)
            self.assertEqual(
                apply(query, quote.replace("63", "630") + "\nX tested."), claims
            )
