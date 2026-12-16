import sqlite3
import unittest

from src.corpus.index import _abbreviation_passages, _comparison_passages


class AbbreviationSearchTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE VIRTUAL TABLE search USING fts5(title,content)")
        self.db.executemany("INSERT INTO search VALUES (?,?)", [
            ("Results", "The CNN architecture achieved a better result."),
            ("Overview", "A convolutional neural network (CNN) is a model for spatial features. "
             "CNNs can use a series of layers to extract information."),
            ("Introduction", "A graph neural network (GNN) is a model for graph-structured data "
             "that learns representations from the nodes and edges."),
        ])

    def test_lowercase_and_other_acronyms(self):
        self.assertEqual(list(_abbreviation_passages(self.db, "giải thích kỹ về mạng cnn")), [1])
        self.assertEqual(list(_abbreviation_passages(self.db, "GNN là gì?")), [2])

    def test_fallback(self):
        for q in ("So sánh GNN và CNN", "RNN là gì", "CNN trong bảng 3"):
            self.assertFalse(_abbreviation_passages(self.db, q))

    def test_compound_and_comparison(self):
        self.db.execute("INSERT INTO search VALUES (?, ?)", ("Networks",
            "A multilayer perceptron (MLP) is a feedforward neural network with at least one hidden layer."))
        self.assertIn(3, _abbreviation_passages(self.db, "MLP là gì"))
        self.assertEqual(list(_comparison_passages(self.db, "CNN khác GNN như thế nào?")), [1, 2])
        self.assertFalse(_comparison_passages(self.db, "CNN vs RNN"))
        self.assertEqual(list(_comparison_passages(self.db, "How does CNN differ from GNN?")), [1, 2])

    def test_duplicate_paragraph_does_not_consume_multiple_slots(self):
        self.db.execute("INSERT INTO search SELECT title, content FROM search WHERE rowid=2")
        self.assertEqual(len(_abbreviation_passages(self.db, "CNN là gì?")), 1)

    def test_polite_requests(self):
        self.assertIn(2, _abbreviation_passages(self.db, "Cho mình hỏi mô hình GNN là gì vậy ạ?"))
        self.assertIn(1, _abbreviation_passages(self.db, "Please explain CNN."))
        self.assertEqual(list(_comparison_passages(self.db, "CNN khác GNN ở điểm nào?")), [1, 2])

    def test_expansion_with_connectors_and_distractors(self):
        self.db.executemany("INSERT INTO search VALUES (?,?)", [
            ("Results", "Their ABC model scores highest."),
            ("Study", "Arrays of Binary Components (ABC) improve evaluation."),
            ("Noise", "About Three Letters (ABC) mismatch."),
        ])
        for question in ("What does ABC stand for?", "ABC là viết tắt của cụm từ tiếng Anh nào?",
                         "Please define ABC and spell out its full name."):
            self.assertEqual(list(_abbreviation_passages(self.db, question)), [4])

    def test_hyphenated_expansion(self):
        self.db.execute("INSERT INTO search VALUES (?,?)",
                        ("Study", "Non-linear Feature Extraction algorithm (NFE) applies to images."))
        self.assertIn(3, _abbreviation_passages(self.db, "Giải thích khái niệm NFE và nêu tên đầy đủ bằng tiếng Anh."))

    def test_expansions_keep_sources_separate(self):
        from src.llm import _ground_expansion
        evidence = [
            dict(page_start=1, focused_prose=True, content="Learning from Data (LD) improves quality."),
            dict(page_start=2, focused_prose=True, content="Linear Discriminant (LD) is useful."),
            dict(page_start=3, focused_prose=True, content="Level Difference (LD) occurs."),
        ]
        q = "What does LD stand for?"
        answer = _ground_expansion(q, "Guess", evidence, {1, 2})
        self.assertIn("Learning from Data [Trang 1]", answer)
        self.assertIn("Linear Discriminant [Trang 2]", answer)
        self.assertNotIn("Level Difference", answer)
        self.assertEqual(_ground_expansion("When?", "Other", evidence, {1}), "Other")

    def test_expansion_with_topic_and_polite_question(self):
        self.assertIn(1, _abbreviation_passages(
            self.db, "Trong thị giác máy tính, CNN là viết tắt của cụm từ nào vậy bạn?"
        ))
