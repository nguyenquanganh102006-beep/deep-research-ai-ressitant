import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.adaptive_qa import gather, intent, synthesize


def chunk(n, doc="a"):
    return dict(chunk_id=str(n), paper_id=doc, page_start=n, page_end=n,
                content="A method with examples and limitations.")


def model(parts, truncated=False):
    client = Mock()
    data = json.dumps({"parts": parts})
    client.chat.return_value = SimpleNamespace(
        message=SimpleNamespace(content=data[:-2] if truncated else data),
        load_duration=0, total_duration=1, done_reason="length" if truncated else "stop",
        prompt_eval_count=100, eval_count=40)
    return client


class AdaptiveTests(unittest.TestCase):
    def test_pseudocode_routing(self):
        for q in ("mã giả của DFS là gì", "Giải thích mã giả BFS từng bước", "What is the pseudocode for Dijkstra?"):
            self.assertEqual(intent(q), "pseudocode")
        for q in ("Mã giả là gì?", "What is pseudocode?", "CNN là gì?"):
            self.assertEqual(intent(q), "definition")
        self.assertEqual(intent("Độ phức tạp của DFS là gì?"), None)
        self.assertEqual(intent("Các biến thể nâng cao của CNN là gì?"), "explain")

    def test_pseudocode_rejects_unrelated_acronym(self):
        wrong = dict(chunk(1), content="Signal processing: DFS frequency features.")
        client = Mock()
        q = "mã giả của DFS là gì"
        out = synthesize(q, intent(q), [wrong], "test", client=client)
        self.assertFalse(out["citations"])
        client.chat.assert_not_called()

    def test_pseudocode_keeps_source_and_explanation(self):
        q = "Mã giả của BFS là gì?"
        block = dict(chunk(7), content="**Algorithm** 1 BFS(G)\n\n1: initialize queue\n2: return tree\n\nOther text")
        find = Mock(side_effect=[[chunk(1)], [block]])
        items = gather(q, intent(q), find)
        client = model([dict(title="Khởi tạo", text="Tạo hàng đợi.", ids=[1])])
        out = synthesize(q, intent(q), items, "test", client=client)
        self.assertEqual(out["citations"], [7])
        self.assertIn("initialize queue", out["answer"])
        self.assertIn("Tạo hàng đợi", out["answer"])
        self.assertNotIn("Other text", out["answer"])

    def test_property_questions(self):
        from src.adaptive_qa import topics
        for mode, prompts in {
            None: ["Điều kiện dừng của DFS là gì?", "Hàm mất mát của mô hình là gì?",
                   "Bộ dữ liệu huấn luyện là gì?", "What is the input to BERT?",
                   "What is the runtime of BFS?", "What is the formula for F1?"],
            "definition": ["Hàm mất mát là gì?", "Độ phức tạp là gì?", "What is a dataset?"],
            "explain": ["Hạn chế của bài này là gì?", "Công dụng của CNN là gì?",
                        "Cách tính F1 là gì?", "Đóng góp chính của bài là gì?", "Kiến trúc của BERT là gì?"]
        }.items():
            for q in prompts:
                with self.subTest(q=q):
                    self.assertEqual(intent(q), mode)
        self.assertEqual(topics("Mã giả BFS và DFS khác nhau thế nào?", "compare"), ["BFS", "DFS"])
        self.assertEqual(topics("DFS là gì trong đồ thị?", "definition"), ["DFS"])

    def test_changed_task_searches_again(self):
        from src.chat_questions import resolve_followup, followup_context
        from src.adaptive_qa import algorithm_name
        past = [("DFS là gì?", "multi", {"cited_definitions": [chunk(1)]})]
        for q in ["Mã giả của nó là gì?", "Nó có mã giả như thế nào?", "What is the pseudocode for it?"]:
            resolved = resolve_followup(q, past)
            self.assertEqual(algorithm_name(resolved), "DFS")
            self.assertEqual(followup_context(q, resolved, past), ("DFS", []))
        past = [("Mã giả của BFS là gì?", "multi", {"answer": "ok"})]
        self.assertEqual(resolve_followup("Độ phức tạp của nó là gì?", past), "Độ phức tạp của BFS là gì?")

    def test_common_phrasings(self):
        from src.adaptive_qa import topics
        self.assertEqual(intent("Tại sao phải chuẩn hóa?"), "explain")
        self.assertEqual(intent("Vì sao CNN dễ quá khớp?"), "explain")
        self.assertEqual(intent("Why use dropout?"), "explain")
        self.assertEqual(intent("Điểm qua các hướng nghiên cứu về dịch máy"), "overview")
        self.assertEqual(intent("Phân tích từng giai đoạn của mô hình"), "deep")
        self.assertEqual(intent("Đối chiếu hai bảng, F1 chênh lệch bao nhiêu?"), None)
        q = "Đối chiếu K-means và DBSCAN về cách tạo cụm"
        self.assertEqual(intent(q), "compare")
        self.assertEqual(topics(q, "compare"), ["K-means", "DBSCAN"])
        self.assertEqual(topics("BFS và DFS khác nhau ở đâu?", "compare"), ["BFS", "DFS"])

    def test_routing(self):
        for expected, questions in {
            "definition": ["CNN là gì?", "What is a transformer?"],
            "explain": ["Giải thích thuật toán này", "How does attention work?"],
            "deep": ["Giải thích kỹ công thức", "Walk me through the architecture"],
            "compare": ["so sánh LSTM và GRU", "CNN vs RNN", "Compare A and B"],
            "overview": ["Tổng quan nghiên cứu về thị giác", "Literature review of RAG"],
            None: ["Tỷ lệ lỗi là bao nhiêu?", "How many images?", "Bảng 1 so sánh những gì?",
                   "What does CNN stand for?", "What is the accuracy in Table 2?",
                   "Giải thích ngắn gọn CNN", "Giá trị của alpha là gì?"]
        }.items():
            for q in questions:
                with self.subTest(q=q):
                    self.assertEqual(intent(q), expected)

    def test_fact_one_lookup(self):
        find = Mock(return_value=[chunk(1)])
        self.assertEqual(gather("bao nhiêu?", None, find), [chunk(1)])
        find.assert_called_once()

    def test_balanced_and_unique(self):
        def find(q):
            return [chunk(2,"b")] if q.startswith("RNN") else [chunk(1)]
        hits = gather("So sánh CNN và RNN", "compare", find, True)
        self.assertEqual([h["chunk_id"] for h in hits], ["1", "2"])

    def test_markdown_comparison(self):
        parts = [dict(title="A|B", text="abc", strength="fast", limitation="slow", ids=[1])]
        r = synthesize("compare", "compare", [chunk(9)], "test", client=model(parts))
        self.assertIn("Ưu điểm", r["answer"])
        self.assertIn(r"A\|B", r["answer"])
        self.assertEqual(r["citations"], [9])

    def test_scope_and_citations(self):
        parts = [dict(title="X", text="first [Trang 99]", ids=[1]),
                 dict(title="Bad", text="omit", ids=[3])]
        r = synthesize("overview", "overview", [chunk(4)], "test", client=model(parts))
        self.assertIn("một bài", r["answer"])
        self.assertNotIn("99", r["answer"])
        self.assertNotIn("omit", r["answer"])
        self.assertEqual(r["citations"], [4])

    def test_two_papers(self):
        parts = [dict(title="X", text="first", ids=[1, 2])]
        r = synthesize("overview", "overview", [chunk(1),chunk(2,"b")], "test",
                       multi=True, client=model(parts))
        self.assertNotIn("một bài", r["answer"])
        self.assertEqual(r["citations"], [1, 2])

    def test_missing_and_length(self):
        r = synthesize("why", "deep", [chunk(4)], "test", client=model([]))
        self.assertFalse(r["citations"])
        self.assertIn("chưa đủ", r["answer"])
        r = synthesize("why", "deep", [chunk(4)], "test",
                       client=model([dict(sentences=["yes.", "next."], ids=[1])], True))
        self.assertTrue(r["output_truncated"])
        self.assertIn("yes", r["answer"])

    def test_bare_followup(self):
        from src.adaptive_qa import expand_request
        q = "Giải thích kỹ hơn đi"
        self.assertEqual(expand_request(q, []), q)
        past = [("Attention là gì?", "engine", {"answer": "x"})]
        resolved = expand_request(q, past)
        self.assertIn("Attention", resolved)
        self.assertEqual(intent(resolved), "deep")
        self.assertEqual(expand_request("Giải thích LSTM", past), "Giải thích LSTM")

    def test_comparison_missing_and_reversed(self):
        first = dict(title="GRU", text="Gates", strength="fast", limitation="unknown", ids=[1])
        other = dict(first, title="RNN", text="Recurrent")
        for parts in ([first], [other, first], []):
            result = synthesize("So sánh GRU với RNN về bộ nhớ", "compare",
                                [chunk(1)], "test", client=model(parts))
            lines = result["answer"].splitlines()
            self.assertEqual(len(lines), 4)
            self.assertTrue(lines[2].startswith("| GRU |"))
            self.assertTrue(lines[3].startswith("| RNN |"))
            if len(parts) < 2:
                self.assertIn("Chưa đủ dữ liệu", lines[3])
                self.assertNotIn("[Trang", lines[3])

    def test_vietnamese_and_english_topics(self):
        from src.adaptive_qa import topics
        cases = [
            ("Giải thích kỹ thuật toán single target tracking, nguyên lý và hạn chế", "deep", ["single target tracking"]),
            ("Giải thích kỹ thuật dropout", "explain", ["dropout"]),
            ("CNN khác RNN như thế nào?", "compare", ["CNN", "RNN"]),
            ("What is the difference between BERT and GPT?", "compare", ["BERT", "GPT"]),
            ("So sánh giữa CNN, RNN và Transformer", "compare", ["CNN", "RNN", "Transformer"]),
            ("Nói rõ hơn về kiến trúc Transformer", "deep", ["Transformer"]),
        ]
        for question, kind, subjects in cases:
            with self.subTest(question=question):
                self.assertEqual(intent(question), kind)
                self.assertEqual(topics(question, kind), subjects)

    def test_unknown_identifier(self):
        client = Mock()
        result = synthesize("Giải thích TZZQ-9012", "explain", [chunk(1)], "test", client=client)
        client.chat.assert_not_called()
        self.assertFalse(result["citations"])

    def test_three_subjects_no_duplicate_rows(self):
        row = dict(title="A", text="fact", strength="fast", limitation="slow", ids=[1])
        parts = [row, dict(row, title="C"), row]
        r = synthesize("So sánh X1, X2 và X3", "compare", [chunk(1)], "test", client=model(
            [dict(r, title="X1" if r["title"]=="A" else "X3") for r in parts]))
        self.assertIn("| X2 | Chưa đủ dữ liệu", r["answer"])
        self.assertIn("| X3 | fact", r["answer"])

    def test_explanations_use_paragraphs_and_keep_last_source(self):
        from src.answer_length import sentences
        parts = [dict(sentences=[f"Topic {i}.", "More details.", "Extra information."], ids=[i])
                 for i in range(1, 5)]
        for mode, limit in (("deep", 12), ("explain", 10), ("overview", 10)):
            client = model(parts)
            result = synthesize("Explain in detail", mode, [chunk(n, str(n)) for n in range(1, 5)],
                                "test", client=client)
            answer = result["answer"]
            self.assertIn("Topic 4.", answer)
            self.assertNotIn("**", answer)
            self.assertEqual(len(list(sentences(answer))), limit)
            self.assertTrue(answer.endswith("[Trang 4]"))
            self.assertEqual(result["citations"], [1, 2, 3, 4])
            schema = client.chat.call_args.kwargs["format"]["properties"]["parts"]
            if mode == "deep":
                schema = schema["anyOf"][0]
            self.assertNotIn("title", schema["items"]["required"])

    def test_seven_claims_allowed_by_pdf_validator(self):
        from general_qa.answer import SCHEMA, validate
        claims = [dict(answer="Result", sources=[1], status="supported")] * 7
        self.assertEqual(SCHEMA["properties"]["claims"]["maxItems"], 7)
        self.assertEqual(len(validate({"claims":claims}, [1])), 7)
        with self.assertRaises(ValueError):
            validate({"claims":claims+claims[:1]}, [1])

    def test_citations_abbreviation_decimal(self):
        from src.answer_length import limit_prose
        block = "See Fig. 2, accuracy 94.6%. [Trang 1] [Trang 2]"
        self.assertEqual(limit_prose(" ".join([block]*8)), " ".join([block]*7))
        self.assertEqual(limit_prose(" ".join([block]*5)), " ".join([block]*5))
