import json
import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest
from src.structured import ui, retrieval


class GroupTests(unittest.TestCase):
    def test_comparison_rejects_other_papers_citation(self):
        from src.answer_synthesis import synthesize
        client = Mock()
        client.chat.return_value = Mock(load_duration=0,total_duration=0,eval_duration=0,
                                       prompt_eval_duration=0,eval_count=0,prompt_eval_count=0)
        evidence = [dict(paper_id=str(i),paper_title=f"Article {i}",page_start=i,page_end=i,
                         chunk_id=str(i),content="Test evidence") for i in (1,2)]
        client.chat.return_value.message.content = json.dumps({"parts":[
            dict(title=f"Bài {i}",text=f"Claim {i}",strength="ok",limitation="none",ids=[1])
            for i in (1,2)]})
        result = synthesize("So sánh phương pháp, dữ liệu và hạn chế", "compare", evidence,
                            "test", client=client, multi=True, by_paper=True)
        self.assertIn("Article 1 | Claim 1",result["answer"])
        self.assertIn("Article 2 | Chưa đủ dữ liệu",result["answer"])
        self.assertNotIn("Claim 2",result["answer"])

    def test_scope(self):
        self.assertEqual(ui.scope_of(["b","a"]), ui.scope_of(["a","b"]))
        self.assertNotEqual(ui.scope_of(["a","b"]), ui.scope_of("a"))
        with self.assertRaises(ValueError):
            ui.scope_of(["a","a"])

    def test_select_and_chat(self):
        app = AppTest.from_string("""
from src.structured import ui
ui.workspace(lambda scope: ("test", [], False), "qwen3.5:4b")
""", default_timeout=20)
        hits = [dict(paper_id=str(i),paper_title=f"Article {i}",year=2025,
                     authors=[],preview="abstract") for i in range(5)]
        app.session_state["hitsTìm bài"] = dict(results=hits,warnings=[])
        def click(label):
            next(b for b in app.button if b.label==label).click().run()
        with (patch.object(ui.api,"paper",side_effect=lambda pid:dict(title="Article "+pid)),
              patch.object(ui.conversations,"begin"), patch.object(ui.conversations,"finish"),
              patch.object(retrieval,"chat",return_value=dict(answer="ok",sources=[])) as chat):
            app.run()
            for i in range(4):
                app.button(key="pick-hit"+str(i)).click().run()
            self.assertTrue(app.button(key="pick-hit4").disabled)
            app.button(key="drop-1").click().run()
            click("Hỏi nhóm đã chọn")
            self.assertEqual(app.radio(key="research_view").value,"Hỏi đáp")
            app.chat_input[0].set_value("So sánh kết quả").run()
            self.assertEqual(chat.call_args.args[1],dict(paper_ids=["0","2","3"]))
            self.assertEqual(chat.call_args.kwargs["mode"],"detail")
            click("Bỏ chọn tất cả")
            self.assertFalse(app.session_state["research_picks"])
            self.assertEqual(app.session_state["research_scope"],ui.scope_of(["0","2","3"]))
            click("Hỏi trên toàn kho")
            self.assertEqual(app.session_state["research_scope"],ui.scope_of())
            self.assertFalse(app.exception or app.warning)
