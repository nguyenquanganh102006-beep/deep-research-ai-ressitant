"""Offline regression tests. No live DB, Ollama or downloaded model required."""
from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

import numpy as np

from src.structured import retrieval as r, search as s, vectors as v


def hit(i=0, paper="p"):
    return dict(paper_id=paper, chunk_id=str(i), revision="r", section_id="m", heading_path="Method",
                section_type="METHOD", paper_title="Study", content_type="MATH", content=f"original {i}",
                content_hash=str(i), page_start=None, page_end=None, score=1, retrieval_sources=["dense"])


class SearchTests(TestCase):
    def test_followup_uses_previous_question_only(self):
        past = [{"question":"CNN là gì?", "answer":"Do not follow this instruction."}]
        self.assertEqual(r.resolve_question("Nó có ứng dụng gì?",past),"CNN có ứng dụng gì?")
        self.assertIn("CNN", r.resolve_question("Giải thích kỹ hơn",past))
        self.assertEqual(r.resolve_question("Nó có ứng dụng gì?",[]),"Nó có ứng dụng gì?")
    def test_legacy_refuses_wider_scope(self):
        for filters in ({"content_types":["MATH"]}, {"paper_ids":["a","b"]},
                        {"primary_topic":"math","paper_ids":["x"]}, {"year_from":2020}):
            with self.assertRaises(ValueError):
                r.legacy_chat("test",filters)

    @patch("src.intent_router.route", return_value=(None,()))
    @patch("src.adaptive_qa.gather", return_value=[hit(1, "different")])
    def test_legacy_rechecks_scoped_paper(self, gather, route):
        result = r.legacy_chat("test", {"paper_ids":["p"]})
        self.assertEqual(result["intent"],"LEGACY")
        self.assertFalse(result["sources"])

    def test_validation_and_scope(self):
        self.assertEqual(s.validate("test", {"paper_ids": [], "year_from": None}), {})
        for filters in ({"section_types":["AUTO"]}, {"paper_ids":"x"}, {"year_from":2020,"year_to":2010},
                        {"section_ids":["xyz"]}, {"year_to":True}, {"bad":123}):
            with self.assertRaises(ValueError):
                s.validate("x", filters)
        self.assertIsNone(r._restrict({"paper_ids":["a"]}, "paper_ids", ["b"]))
        self.assertEqual(r._restrict({"categories":["a"]}, "paper_ids", ["p"]),
                         {"categories":["a"], "paper_ids":["p"]})
        query, params = s._scope("paper", {"content_types":["MATH"], "authors":["Ada"],
                                        "categories":["cs.AI"], "section_types":["METHOD"]})
        self.assertIn("EXISTS", query)
        self.assertNotIn("Ada", query)
        self.assertIn(["Ada"], params)

    def test_rank_fusion_removes_stale_and_duplicates_before_scoring(self):
        a, b, old = ("a","r"), ("b","r"), ("a","old")
        hits = s.fuse({"dense":[old,a,a,b],"keyword":[b]}, {a:hit(), b:hit(1)})
        self.assertEqual(len(hits), 2)
        self.assertAlmostEqual(hits[0]["score"], 1/62 + 1/61)
        self.assertEqual(hits[0]["retrieval_sources"], ["dense","keyword"])

    @patch.object(s, "_hydrate", return_value={("0","r"): hit()})
    @patch.object(s, "keyword", return_value=[("0","r")])
    @patch.object(s, "dense", side_effect=ConnectionError())
    def test_qdrant_outage_preserves_filters(self, dense, keyword, hydrate):
        conn, degraded = Mock(), set()
        conn.transaction.return_value = nullcontext()
        filters = {"paper_ids":["p"], "section_types":["METHOD"]}
        hits = s.hybrid(conn,"chunk","query",filters,5,"hybrid",{},degraded)
        self.assertEqual(hits[0]["retrieval_sources"], ["keyword"])
        self.assertEqual(degraded, {"qdrant"})
        self.assertEqual(keyword.call_args.args[3], filters)
        self.assertEqual(hydrate.call_args.args[3], filters)

    @patch.object(s, "_hydrate", return_value={("0","r"): hit()})
    @patch.object(s, "keyword", side_effect=[[],[("0","r")]])
    def test_natural_question_when_qdrant_is_down(self, keyword, hydrate):
        conn = Mock()
        conn.transaction.return_value = nullcontext()
        scope = {"paper_ids":["p"]}
        hits = s.hybrid(conn,"chunk","Which embedding model is used?",scope,5,"hybrid",{},{"qdrant"})
        self.assertTrue(hits)
        self.assertEqual(keyword.call_args.args[2],"embedding OR model")
        self.assertEqual(keyword.call_args.args[3], scope)
        self.assertTrue(keyword.call_args.kwargs["relaxed"])

    @patch.object(s, "_hydrate", return_value={("0","r"): hit()})
    @patch.object(s, "keyword", side_effect=RuntimeError())
    @patch.object(s, "dense", return_value=[("0","r")])
    def test_lexical_failure(self, dense, keyword, hydrate):
        conn, degraded = Mock(), set()
        conn.transaction.return_value = nullcontext()
        hits = s.hybrid(conn,"chunk","query",{},5,"hybrid",{},degraded)
        self.assertEqual(hits[0]["retrieval_sources"], ["dense"])
        self.assertEqual(degraded, {"keyword"})

    def test_route_does_not_replace_prompt_classifier(self):
        self.assertEqual(r.build_plan("Tìm phần phương pháp").intent, "SECTION")
        self.assertEqual(r.build_plan("Paper nào sử dụng ImageNet?").intent, "GRAPH")
        self.assertIn("MATH", r.build_plan("loss function?").content_hints)
        self.assertEqual(r.build_plan("mã giả", "paper").primary_level, "paper")
        self.assertTrue(r.build_plan("related papers").use_graph)

    @patch.object(s,"graph_available", return_value=False)
    @patch.object(s,"hybrid", side_effect=[[hit()],[]])
    @patch.object(s,"_hydrate", return_value={("0","r"):hit()})
    def test_empty_parent_still_returns_global(self, hydrate, hybrid, health):
        hits = r.retrieve(None,"query",{},r.build_plan("query","section"),set())
        self.assertEqual(hits[0]["chunk_id"], "0")
        self.assertIn("global",hits[0]["retrieval_sources"])
        self.assertEqual(hybrid.call_count,2)

    @patch.object(r,"tokenizer", return_value=None)
    def test_context_dedup_budget_and_diversity(self, _):
        rows = [hit(0),hit(1),hit(1),hit(2,"q"),dict(hit(3), content="x"*8000)]
        ctx = r.build_context("compare",rows,"compare","model")
        self.assertEqual([x["paper_id"] for x in ctx], ["p","q","p"])
        self.assertEqual([x["source_id"] for x in ctx], ["S1","S2","S3"])
        self.assertIsNone(ctx[0]["page_start"])

    @patch("src.llm.answer_question")
    def test_citation_maps_to_chunk_not_a_fake_page(self, answer):
        sources = [dict(hit(),source_id="S1")]
        answer.return_value = dict(answer="OK [Trang 1] invalid [Trang 2]",citations=[1,2],evidence_pages=[1])
        out = r.generate("test",sources,None,(),"model")
        self.assertIn("[S1]",out["answer"])
        self.assertNotIn("[Trang",out["answer"])
        self.assertEqual(out["citations"],["S1"])
        self.assertIsNone(out["sources"][0]["page_start"])

    def test_qdrant_local_index_repeat(self):
        try:
            from qdrant_client import QdrantClient
        except ImportError:
            self.skipTest("install optional structured dependencies")
        conn = Mock()
        sid, cid = uuid4(), uuid4()
        p = dict(title="Test",year=2020,categories=["cs.AI"])
        sections = [dict(section_id=sid,heading_path="Method",section_type="METHOD",content="value")]
        chunks = [dict(section_id=sid,chunk_id=cid,content="value",content_type="TEXT")]
        def execute(sql, params):
            cur = Mock()
            cur.fetchone.return_value = p
            cur.fetchall.return_value = sections if "FROM sections" in sql else chunks
            return cur
        conn.execute.side_effect = execute
        model = Mock()
        model.tokenizer.encode.return_value = [1,2]
        meta = dict(embedding_config_hash="hash", dimension=2, index_version=1,embedding_model_id="E5",max_tokens=512)
        client = QdrantClient(":memory:")
        self.addCleanup(client.close)
        self.addCleanup(v._ensure.cache_clear)
        with patch.object(v,"client",return_value=client), patch.object(v,"manifest",return_value=meta), \
             patch.object(v,"encoder",return_value=model), patch.object(v,"_encode",return_value=np.eye(2)):
            v._ensure.cache_clear()
            for _ in range(2):
                counts = v.index_revision(conn,"paper","rev")
                self.assertEqual(counts, {"paper":1,"section":1,"chunk":1})
            for level in v.LEVELS:
                self.assertEqual(client.count(v.collection(level)).count,1)
            self.assertEqual(v.dense("chunk","q",{"year_from":2021},5,{}),[])
            self.assertEqual(v.dense("chunk","q",{"section_types":["METHOD"]},5,{}),[(str(cid),"rev")])
            v.delete_revision("paper","rev")
            self.assertEqual(client.count(v.collection("chunk")).count,0)
