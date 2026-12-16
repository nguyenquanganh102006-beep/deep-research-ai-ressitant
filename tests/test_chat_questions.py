import unittest

from src.chat_questions import question_error, resolve_followup, followup_context


class ChatQuestions(unittest.TestCase):
    def test_input(self):
        self.assertTrue(question_error("???"))
        self.assertTrue(question_error("x" * 2001))
        self.assertIsNone(question_error("MLP là gì"))

    def test_followup(self):
        prompt = "Nó khác RNN như thế nào?"
        previous = [("Mạng CNN là gì?", "multi", {"result": {}})]
        self.assertEqual(resolve_followup(prompt, previous), "CNN khác RNN như thế nào?")
        self.assertEqual(resolve_followup(prompt, []), prompt)
        self.assertEqual(resolve_followup(prompt, [("CNN", "multi", {"error": "offline"})]), prompt)
        self.assertEqual(resolve_followup("PCA là gì?", previous), "PCA là gì?")

    def test_context_respects_scope_and_topic_changes(self):
        excerpts = [{"chunk_id": "initial"}]
        past = [("MLP là gì?", "multi", {"cited_definitions": excerpts})]
        q = "Nó có bao nhiêu lớp ẩn?"
        resolved = resolve_followup(q, past)
        self.assertEqual(resolved, "MLP có bao nhiêu lớp ẩn?")
        self.assertEqual(followup_context(q, resolved, past), ("MLP", excerpts))
        self.assertEqual(followup_context(q, q, []), (None, []))
        self.assertEqual(followup_context("RNN là gì?", "RNN là gì?", past), (None, []))
        past.append((q, "multi", {"subject": "MLP", "cited_definitions": excerpts}))
        self.assertEqual(resolve_followup("Nó dùng hàm nào?", past), "MLP dùng hàm nào?")

    def test_english_comparison_retrieves_both_subjects(self):
        past = [("What is BERT?", "multi", {"cited_definitions": [{"chunk_id": "intro"}]})]
        q = "How does it differ from CNN?"
        resolved = resolve_followup(q, past)
        self.assertEqual(resolved, "How does BERT differ from CNN?")
        self.assertEqual(followup_context(q, resolved, past), (None, []))

    def test_numbered_sources_hide_internal_ids_but_retain_trace(self):
        from src.llm import _format_evidence
        trace = []
        context = _format_evidence(
            [{"chunk_id": "internal-id", "page_start": 1, "page_end": 1, "content": "Text."}],
            numbered_sources=True, trace=trace,
        )
        self.assertEqual(context, "[Trang 1]\nText.")
        self.assertEqual(trace[0]["chunk_id"], "internal-id")

    def test_list_of_names(self):
        from src.chat_questions import names_only, omit_inline_assignments
        self.assertTrue(names_only("Nó dùng hàm nào?"))
        self.assertFalse(names_only("Công thức nào mô tả hàm đó?"))
        self.assertFalse(names_only("CNN khác RNN như thế nào?"))
        self.assertEqual(omit_inline_assignments("A, f(x) = x [+], and B, g(t) = h(t)."), "A, and B.")
