"""Opt-in functional checks with the local V7 model and real Corpus C pages."""
import os
import unittest


@unittest.skipUnless(os.getenv("DR_TEST_OLLAMA") == "1", "Requires published corpus and local Qwen")
class LiveQA(unittest.TestCase):
    def test_sources(self):
        from src.structured.api import Chat, ask
        from src.structured.db import connect
        from src.structured.ingest import local_path
        import pymupdf

        cases = [
            ("arxiv:1806.09751", "Which embedding model is used to capture latent contextual features of noun phrases?", 4),
            ("arxiv:1201.3593", "In Section 2 Exact Penalty Methods, write the formula relating the gradient of f(x) to the differential df(x).", 3),
            ("arxiv:1401.6399", "What are the two inputs of Algorithm 2, the V1 intersection algorithm?", 14),
        ]
        for pid, question, page in cases:
            with self.subTest(pid=pid), connect() as conn:
                result = ask(Chat(question=question,filters={"paper_ids":[pid]}))
                print(pid,result["answer"][:300],result["citations"],flush=True)
                self.assertNotEqual(result["intent"],"LEGACY")
                self.assertTrue(result["sources"])
                self.assertTrue(result["citations"])
                for source in result["sources"]:
                    self.assertEqual(pid,source["paper_id"])
                    row = conn.execute("""SELECT p.source_path,c.content,c.page_start FROM chunks c
                        JOIN sections s USING(section_id) JOIN papers p ON p.paper_id=s.paper_id
                        AND p.active_revision=s.revision WHERE p.paper_id=%s AND c.chunk_id=%s""",
                        (pid,source["chunk_id"])).fetchone()
                    self.assertEqual((row["content"],row["page_start"]),(source["content"],source["page_start"]))
                if result["citation_unit"]=="page":
                    with pymupdf.open(local_path(row["source_path"])) as pdf:
                        self.assertTrue(all(1<=page<=len(pdf) for page in result["citations"]))
                    self.assertIn(page, result["citations"])
                else:
                    self.assertLessEqual(set(result["citations"]),{s["source_id"] for s in result["sources"]})
                    self.assertIn(page, {s["page_start"] for s in result["sources"] if s["cited"]})

    def test_two_papers(self):
        from src.structured.api import Chat, ask
        ids = ["arxiv:1806.09751","arxiv:1401.6399"]
        result = ask(Chat(question="So sánh mục tiêu nghiên cứu của hai bài về sparse entity extraction và SIMD intersection.",
                          filters={"paper_ids":ids}))
        print(result["answer"][:350],result["citations"],flush=True)
        self.assertEqual({s["paper_id"] for s in result["sources"]},set(ids))
        self.assertTrue(result["citations"])
        self.assertLessEqual(set(result["citations"]),{s["source_id"] for s in result["sources"]})
