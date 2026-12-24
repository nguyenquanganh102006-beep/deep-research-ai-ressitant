from src.structured import db,graph
from src.structured.graph_extract import References, uid
from unittest.mock import patch
from contextlib import nullcontext
import json
from uuid import uuid4
import os
import unittest


@unittest.skipUnless(os.getenv("DR_GRAPH_INTEGRATION")=="1","Set DR_GRAPH_INTEGRATION=1 after schema creation")
class TestGraphTransactions(unittest.TestCase):
    def test_rollback(self):
        from scripts.build_knowledge_graph import store
        namespace=uuid4().hex
        with db.connect() as c, graph.session() as s:
            with s.begin_transaction() as tx:
                try:
                    c.execute("CREATE TEMP TABLE papers (LIKE public.papers INCLUDING ALL) ON COMMIT DROP")
                    for table in ("sections","chunks","citations","ingest_jobs"):
                        c.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING ALL) ON COMMIT DROP")
                    a,b=namespace+"p1",namespace+"p2"
                    sid,cid=uid(a,"s"),uid(a,"c")
                    paper=dict(paper_id=a,active_revision="probe",authors=["Tester"],title="Probe A")
                    target=dict(paper_id=b,active_revision="probe",authors=[],title="Probe B",arxiv_id="1706.03762")
                    content="We evaluate our model on ProbeDataset."
                    ch=dict(content=content,paper_id=a,revision="probe",section_id=sid,chunk_id=cid,section_type="EXPERIMENT")
                    for p in [paper,target]:
                        c.execute("insert into papers (paper_id,title,authors,source_path,source_hash,status,active_revision) values (%s,%s,%s,'probe','probe','READY','probe')",(p["paper_id"],p["title"],json.dumps(p["authors"])))
                    c.execute("insert into sections(section_id,paper_id,revision,heading,heading_path,section_type,section_order,content) values (%s,%s,'probe','Experiments','Experiments','EXPERIMENT',0,%s)",(sid,a,content))
                    c.execute("insert into chunks(chunk_id,section_id,chunk_order,content,content_type,token_count,content_hash) values(%s,%s,0,%s,'TEXT',7,'probe')",(cid,sid,content))
                    refs=list(References([paper,target]).rows(paper,[dict(section_id=sid,content="[1] See arXiv:1706.03762.")]))
                    ce=graph.edge(paper,graph.paper_node(target),"CITES",refs[0]["reference_text"],"reference")
                    ce["props"].update(citation_id=refs[0]["citation_id"],section_id=sid)
                    edges=list(graph.authors(paper))+[graph.edge(paper,graph.entity("Dataset","ProbeDataset"),"EVALUATED_ON",content,"rule_extraction",ch)]+[ce]
                    class Session:
                        def execute_write(self,fn,*args): return fn(tx,*args)
                    for _ in range(2): self.assertEqual(store(c,Session(),paper,refs,edges,"probe",None),"READY")
                    with patch.object(graph,"session",side_effect=lambda:nullcontext(tx)),patch.object(db,"connect",side_effect=lambda:nullcontext(c)):
                        self.assertEqual(len(graph.neighbors(a)["edges"]),3)
                        self.assertEqual(graph.find_papers_by_dataset(graph.entity("Dataset","ProbeDataset")["id"])[0]["paper_id"],a)
                        self.assertEqual(graph.get_citations(a)[0]["paper_id"],b)
                        self.assertEqual(graph.get_citations(b,"incoming")[0]["paper_id"],a)
                        self.assertEqual(graph.find_entity("ProbeDataset")[0]["type"],"Dataset")
                        self.assertEqual(graph.candidates("ProbeDataset")[0]["evidence_ids"],[cid])
                        c.execute("UPDATE papers SET status='INACTIVE' WHERE paper_id=%s",(a,))
                        self.assertFalse(graph.neighbors(a)["edges"])
                finally:
                    tx.rollback()
                    c.rollback()
