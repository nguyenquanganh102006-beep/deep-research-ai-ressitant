import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import conversations as chat


class ConversationTests(unittest.TestCase):
    def test_threads_survive_reopen_and_stay_scoped(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chat, "DATA_ROOT", Path(tmp)):
            first = chat.begin("library:all", "one", "Câu đầu", "multi")
            self.assertIsNone(chat.history("library:all", "one")[0][2])
            chat.finish(first, {"answer": "Đúng", "citations": [1]})
            chat.begin("library:all", "two", "Khác", "multi")
            chat.begin("library:all", "one", "Câu sau", "multi")
            self.assertEqual([r[2] for r in chat.recent("SAU")], ["Câu đầu"])
            self.assertEqual(chat.threads("library:all")[0][1::2], ("Câu đầu", 2))
            self.assertEqual(chat.history("library:all", "one")[0][2]["citations"], [1])
            self.assertEqual(chat.history("pdf:other", "one"), [])
            self.assertEqual(len(chat.history("library:all", "two")), 1)

    def test_watch_only_pending_in_current_chat(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chat, "DATA_ROOT", Path(tmp)):
            turn = chat.begin("library:all", "one", "hello", "multi")
            self.assertEqual(chat.waiting_turns("library:all", "one"), (turn,))
            self.assertFalse(chat.waiting_turns("library:all", "other"))
            self.assertFalse(chat.waiting_turns("pdf:a", "one"))
            chat.finish(turn, {"answer": "done"})
            self.assertFalse(chat.waiting_turns("library:all", "one"))

    def test_delete_thread_is_scoped_and_late_reply_cannot_replace_new_turn(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chat, "DATA_ROOT", Path(tmp)):
            chat.begin("pdf:a", "one", "keep", "model")
            chat.begin("library:all", "two", "keep", "model")
            chat.begin("library:all", "one", "remove", "model")
            pending = chat.begin("library:all", "one", "remove too", "model")
            self.assertEqual(chat.delete_thread("library:all", "one"), 2)
            self.assertEqual(chat.delete_thread("library:all", "one"), 0)
            self.assertEqual(chat.history("library:all", "one"), [])
            self.assertFalse(chat.recent("remove"))
            self.assertEqual(len(chat.recent("keep")), 2)
            new = chat.begin("library:all", "new", "new", "model")
            chat.finish(pending, {"answer": "late"})
            self.assertGreater(new, pending)
            self.assertIsNone(chat.history("library:all", "new")[0][2])
