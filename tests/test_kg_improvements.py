import json
import unittest
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from src.structured import graph, graph_extract as ge, graph_query as q, retrieval

P=dict(paper_id="p",active_revision="r",title="Paper",year=2020,authors=["Ada Brown"])
C=dict(paper_id="p",revision="r",section_type="METHOD",section_id="s",chunk_id="c")


class Improvements(unittest.TestCase):
    def test_roles(self):
        for text,pred,status in [
            ('Previous work states: “We use BERT.”','MENTIONS','ATTRIBUTED'),
            ('We evaluate our model on KITTI in future work.','MENTIONS','HYPOTHETICAL'),
            ('We do not use BERT.','MENTIONS','NEGATED'),
            ('We plan to evaluate on KITTI.','MENTIONS','HYPOTHETICAL'),
            ('BERT is included as a comparison baseline.','BASELINE','BASELINE'),
            ('We evaluate our proposed model on KITTI.','EVALUATED_ON','ASSERTED'),
            ('We propose BERT.','PROPOSES','ASSERTED')]:
            with self.subTest(text=text):
                e=ge.rules(P,[dict(C,content=text)])[0]
                self.assertEqual((e["predicate"],e["props"]["claim_status"]),(pred,status))
                self.assertEqual(e["props"]["source_status"],"SOURCE_MATCHED")

    def test_grounding(self):
        c=dict(C,content='Previous work states: “We use BERT.” We use StarLens. We use BrightNet.')
        raw=json.dumps(dict(claims=[dict(sentence_index=i,name=n,type="Model",predicate="USES")
                                   for i,n in enumerate(["BERT","StarLens","BrightNet"])]))
        rows=ge.expand(raw,c,['We use BERT.',"We use StarLens.","We use BrightNet."])
        result=ge.validate(P,[c],rows.model_dump_json())
        self.assertEqual([e["predicate"] for e in result],["MENTIONS","USES","USES"])
        self.assertEqual(result[1]["target"]["label"],"StarLens")
        rows.relations[1].evidence_text="We use StarLens in a lab."
        with self.assertRaises(ValueError):
            ge.validate(P,[c],rows.model_dump_json())

    def test_later_chunks_and_aliases(self):
        chunks=[dict(C,content="We use BERT."),dict(C,chunk_id="later",content="We use Adam.")]
        self.assertEqual([c["chunk_id"] for c,_ in ge.batches(chunks)],["c","later"])
        for alias,name in [("ViT","Vision Transformer"),("MHA","Multi-head attention"),("RAG","Retrieval-augmented generation")]:
            kind=ge.LEXICON[ge.norm(alias)][0]
            self.assertEqual(ge.entity(kind,alias),ge.entity(kind,name))
        item=ge.rules(P,[dict(C,content="We use Solar Tracking Network (STN).")])[0]
        self.assertEqual(item["target"]["aliases"],["STN"])
        self.assertEqual(item["target"]["alias_source"],"p")

    def test_direct(self):
        for text,ok in [("BERT uses Adam.",True),("BERT and Adam.",False),("BERT never uses Adam.",False)]:
            edges=ge.rules(P,[dict(C,content=text)])
            self.assertEqual(any(e["predicate"]=="USES_METHOD" for e in edges),ok)

    def test_shared_node_typography_keeps_exact_quote(self):
        for name,text in [('“Big Data”','BIG DATA'),('Dataset D','dataset _𝐷_'),
                          ("Cohen's 𝜅","Cohen’s _κ_"),('ℓ2 regularization','L2 regularization')]:
            target = ge.entity('Concept',name)
            props = dict(source_type='llm_extraction',evidence_text=text)
            self.assertTrue(graph.semantic_ok('MENTIONS',{},target,props,dict(C,content=text)))
            self.assertFalse(graph.semantic_ok('MENTIONS',{},target,props,dict(C,content='Other')))
            self.assertFalse(graph.semantic_ok('MENTIONS',{},target,dict(props,evidence_text='Other'),
                                               dict(C,content='Other')))

    def test_boolean(self):
        names={}
        for alias,label in [("use","Universal Sentence Encoder"),("on","On")]:
            node=ge.entity("Model",label)
            names[alias]={node["id"]:node}
        self.assertFalse(q.parse_terms("Which papers are evaluated on KITTI?", names)["conditions"])
        self.assertEqual(q.parse_terms("Which papers use USE?", names)["conditions"][0]["entity_name"],
                         "Universal Sentence Encoder")
        edges=[]
        for name,kind,pred,pids in [("BERT","Model","USES","ab"),("SQuAD","Dataset","EVALUATED_ON","bc")]:
            n=ge.entity(kind,name)
            names[name.lower()]={n["id"]:n}
            for pid in pids:
                edges.append(dict(src=graph.paper_node(dict(P,paper_id=pid)),dst=n,kind=pred,
                                  props=dict(chunk_id=pid+name,claim_status="ASSERTED",evidence_text=name)))
        with patch.object(graph,"_adjacent",return_value=edges):
            for op,ids in [("AND",["b"]),("OR",["a","b","c"])]:
                plan=q.parse_terms(f"Which papers use BERT {op} are evaluated on SQuAD?",names)
                self.assertEqual([r["predicate"] for r in plan["conditions"]],["USES","EVALUATED_ON"])
                self.assertEqual([p["paper_id"] for p in q.confirmed(plan)],ids)
                self.assertFalse(q.confirmed(plan,{"paper_ids":["outside"]}))
            self.assertFalse(q.confirmed(q.parse_terms("BERT AND UnknownMethod",names)))

    def test_related_only(self):
        s=dict(matched_relations=[],relation_status="VECTOR_RELATED",chunk_id="c")
        result=retrieval.graph_answer("query",[s],dict(degraded_components=[],citations=[]),"qwen",{})
        self.assertIn("Chưa tìm thấy",result["answer"])
        self.assertEqual(result["citations"],[])
        self.assertEqual(result["sources"][0]["relation_status"],"VECTOR_RELATED")

    def test_reference(self):
        r=ge.References([dict(P,title="Extremely precise visual tracking under occlusion")])
        self.assertEqual(r.resolve("Brown 2020. Extremely precise visual track-\ning under occlusion.")[2],"p")
        self.assertEqual(r.resolve("Brown 2020. Extremely precise visual tracklng under occlusion.")[2],"p")
        self.assertIsNone(r.resolve("Green 2020. Extremely precise visual tracklng under occlusion.")[2])
        self.assertEqual(r.resolve("https://doi.org/10.1234/other")[3],"EXTERNAL")


    def test_cache_after_interruption(self):
        def reply(name):
            data=dict(claims=[dict(name=name,type="Model",predicate="USES",sentence_index=0)])
            return SimpleNamespace(message=SimpleNamespace(content=json.dumps(data)))
        chunks=[dict(C,content="We use BERT."),dict(C,chunk_id="later",content="We use BrightNet.")]
        with TemporaryDirectory() as folder,patch.object(ge,"DATA_ROOT",Path(folder)),patch("src.llm.ollama_client") as client:
            chat=client.return_value.chat
            chat.side_effect=[reply("BERT"),TimeoutError(),reply("BrightNet")]
            with self.assertRaises(TimeoutError):
                list(ge.extract_llm(P,chunks))
            rows=list(ge.extract_llm(P,chunks))
            self.assertEqual([r["target"]["label"] for r in rows],["BERT","BrightNet"])
            self.assertEqual(chat.call_count,3)

    def test_explicit_dataset_reference(self):
        text="We evaluate on the KITTI dataset (Geiger et al., 2013)."
        self.assertEqual(ge.rules(P,[dict(C,content=text)])[0]["predicate"],"EVALUATED_ON")

    @unittest.skipUnless(os.getenv("DR_TEST_OLLAMA")=="1","Needs indexed Corpus C")
    def test_graph_chat(self):
        from src.structured.api import Chat, ask, GraphSearch, graph_search
        result=ask(Chat(question="Which papers are evaluated on KITTI?",mode="graph",
                        filters={"paper_ids":["arxiv:1906.06310"]}))
        self.assertEqual(result["sources"][0]["relation_status"],"GRAPH_CONFIRMED")
        self.assertIn("EVALUATED_ON KITTI",result["answer"])
        self.assertIn("S1",result["citations"])
        self.assertEqual(result["sources"][0]["page_start"],7)
        self.assertIn("We evaluate on the KITTI dataset",result["sources"][0]["evidence_text"])
        print("graph QA",result["answer"][:280],flush=True)
        no=graph_search(GraphSearch(query="Which papers use BERT AND are evaluated on SQuAD?",
                                    filters={"paper_ids":["arxiv:1906.06310"]}))
        self.assertFalse(no["confirmed"])
        self.assertTrue(no["related"])
        self.assertTrue(all(r["relation_status"]=="VECTOR_RELATED" for r in no["related"]))
