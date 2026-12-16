import unittest

from general_qa.claim_audit import flags, quantities


class AuditTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(
            quantities("−4,2 điểm phần trăm"), quantities("-4.2 percentage points")
        )
        self.assertNotEqual(quantities("4.2%"), quantities("4.2 percentage points"))
        self.assertNotEqual(quantities("1,000"), quantities("1"))
        self.assertNotEqual(quantities("5M"), quantities("5m"))
        self.assertFalse(quantities("K2 BERT12"))

    def test_check_only(self):
        claim = {"answer": "5 kg", "status": "supported"}
        self.assertEqual(flags(claim, ["5 ms"]), ["check_unit"])
        self.assertEqual(flags(claim, ["3 kg and 2 kg"]), ["check_value_or_derivation"])
        claim["status"] = "missing"
        self.assertEqual(flags(claim, ["5 kg"]), ["check_missing_status"])
        self.assertIn("no_pdf_quote", flags(claim, []))
