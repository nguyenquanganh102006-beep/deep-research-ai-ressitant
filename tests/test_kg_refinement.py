"""Offline KG regression checks. Only fakes for graph, model and storage clients."""
import unittest
from unittest.mock import MagicMock, patch

from scripts import build_knowledge_graph as builder, refine_knowledge_graph as refine
from src.structured import api, graph, graph_query as gq
from src.structured.evaluation import evaluations
from src.structured.relation_validator import explicit_relations, classify


class Refinement(unittest.TestCase):
    def test_negative(self):
        for q in ("Which papers do not use BERT?", "Bài nào dùng CNN nhưng không dùng BERT?",
                  "Which papers use Adam without BERT?"):
            self.assertTrue(gq.parse(q)["negative"])

    def test_connectives_and_ambiguity(self):
        names={s:{s:dict(id=s,label=s,type=k)} for s,k in
               (("bert","Model"),("adam","Method"),("kitti","Dataset"))}
        self.assertIn("unresolved",gq.parse_terms("BERT or unknown",names))
        self.assertIn("incompatible",gq.parse_terms("use KITTI",names))
        for join in ("and","or"):
            p=gq.parse_terms("use BERT "+join+" Adam",names)
            self.assertEqual((p["operator"],len(p["conditions"])),(join.upper(),2))
        names["abc"]={"a":{},"b":{}}
        self.assertIn("ambiguous",gq.parse_terms("use ABC",names))

    def test_versions(self):
        for s in ("SQuAD 2.0","CIFAR-10-C"):
            hits=list(evaluations("RESULTS",f"We evaluate on {s}.",{"squad","cifar-10"}))
            self.assertEqual({h[1] for h in hits},{s})

    def test_context(self):
        for q in ("In the literature, BrightNet achieves 84.1% accuracy on CIFAR10.",
                  "We evaluate a model trained on CIFAR10.", "We plan to evaluate on CIFAR10."):
            self.assertFalse(list(evaluations("RESULTS",q,{"cifar10"})))
            i=q.index("CIFAR10")
            self.assertNotEqual(classify("RESULTS","Dataset",q,i,i+7)[0],"EVALUATED_ON")

    def test_coordination(self):
        q="We employ BERT for feature extraction and Adam for optimization."
        self.assertEqual([(v[2],v[3]) for v in explicit_relations("METHOD",q)],
                         [("BERT","USES"),("Adam","USES")])
        self.assertEqual(next(evaluations("RESULTS","Experiments are conducted on the KITTI dataset.",set()))[1],"KITTI")

    def test_offline_build(self):
        conn,resolver=MagicMock(),MagicMock()
        with patch.object(builder,"cached_rules",return_value=[]), patch.object(graph,"authors",return_value=[]), \
                patch("src.structured.graph_quality.reconcile",return_value=[]) as rec, \
                patch.object(builder,"resilient_extraction") as llm:
            builder.collect(conn,dict(paper_id="p",active_revision=1),resolver,{},False)
            rec.assert_called_once()
            llm.assert_not_called()

    def test_old_revision(self):
        row=dict(src={},dst=dict(type="Dataset"),props=dict(paper_id="p",revision=1))
        with patch.object(graph,"_active",return_value={"p":dict(graph_status="READY",active_revision=2)}):
            self.assertEqual(graph._checked([row],MagicMock()),[])

    def test_fallback(self):
        hit=dict(paper_id="p",retrieval_sources=["dense"])
        with patch.object(api.search,"search",return_value=dict(results=[hit],warnings=[],degraded_components=[])), \
                patch.object(gq,"parse",side_effect=ConnectionError):
            result=api.graph_search(api.GraphSearch(query="Which papers use BERT?"))
            self.assertFalse(result["confirmed"])
            self.assertEqual(result["related"][0]["relation_status"],"VECTOR_RELATED")

    def test_paging(self):
        with patch.object(graph,"session") as session,patch("src.structured.db.connect"), \
                patch.object(graph,"_checked",side_effect=lambda rows,c:rows), \
                patch.object(graph,"_papers",side_effect=lambda rows,*args:rows[0]):
            run=session.return_value.__enter__.return_value.run
            run.return_value.data.side_effect=[[False]*200,[True]]
            self.assertEqual(list(graph._adjacent(["x"],1,filters={"year_from":2010})),[True])
            self.assertEqual(run.call_args.kwargs["offset"],200)
            self.assertIn("LIMIT $cap",run.call_args.args[0])

    def test_no_join_across_experiments(self):
        edge=dict(src=dict(id="a"),dst=dict(label="KITTI"),props=dict(claim_status="ASSERTED"))
        with patch.object(graph,"_adjacent",return_value=[edge]):
            a,b=graph.experiment_rows({"a":"First","b":"Second"})
            self.assertIsNone(a["result_model"])
            self.assertEqual(b,dict(paper="Second"))

    def test_resume(self):
        tx=MagicMock()
        tx.run.return_value.single.return_value={"n":1}
        row=dict(predicate="USES",target=dict(type="Model",id="m"),props=dict(edge_id="e"))
        for _ in range(2):
            refine.store_batch(tx,[row],"test")
        for call in tx.run.call_args_list:
            self.assertIn("MERGE (p)-[r:USES {edge_id:row.props.edge_id}]",call.args[0])

    def test_metric_or_loss(self):
        row=dict(kind="USES",dst=dict(type="Method",label="Mean squared error"),
                 props=dict(evidence_text="We report mean squared error."))
        self.assertTrue(graph._type_conflict(row))
        row["props"]["evidence_text"]="We use mean squared error as the loss."
        self.assertFalse(graph._type_conflict(row))

    def test_specific_split(self):
        names={"kitti":{"d":dict(id="d",type="Dataset",label="KITTI")}}
        p=gq.parse_terms("evaluated on KITTI test set",names)
        self.assertEqual(p["conditions"][0]["data_split"],"test")
        with patch.object(graph,"_adjacent",return_value=[dict(src={},dst={},props=dict(data_split="validation"))]):
            self.assertFalse(gq.confirmed(p))

    def test_negative_overrides_explicit_filters(self):
        with patch.object(api.search,"search",return_value=dict(results=[],warnings=[],degraded_components=[])):
            req=api.GraphSearch(query="Which studies do not use BERT?",
                                conditions=[api.Condition(predicate="USES",entity_id="bert")])
            self.assertTrue(api.graph_search(req)["plan"]["negative"])
