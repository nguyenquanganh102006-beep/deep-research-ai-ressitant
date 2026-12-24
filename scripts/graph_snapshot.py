"""Offline snapshot of the derived KG and reference rows. No PDFs or vectors."""
import argparse
import gzip
import json
from pathlib import Path
from collections import defaultdict

from src.structured import graph, db
from scripts.build_knowledge_graph import store


def backup(path):
    with db.connect() as c, graph.session() as s, gzip.open(path,"xt",encoding="utf8") as out:
        def emit(kind,row):
            out.write(json.dumps([kind,row],default=str,ensure_ascii=False)+"\n")
        for p in c.execute("SELECT * FROM papers WHERE status='READY'"):
            emit("paper",p)
        with c.cursor(name="saved_refs") as refs:
            refs.execute("""SELECT c.* FROM citations c JOIN papers p ON p.paper_id=c.source_paper_id
                AND p.active_revision=c.revision WHERE p.status='READY'""")
            for r in refs:
                emit("ref",r)
        for row in s.run("""MATCH (a:Research)-[r]->(b:Research) RETURN properties(a) AS src,
                   properties(b) AS dst, properties(r) AS props,type(r) AS kind"""):
            emit("edge",row.data())
        emit("done",graph.stats())


def restore(path):
    refs,edges=defaultdict(list),defaultdict(list)
    papers={}
    with gzip.open(path,"rt",encoding="utf8") as saved:
        for line in saved:
            kind,r=json.loads(line)
            if kind=="ref":
                refs[r["source_paper_id"]].append(r)
            elif kind=="paper":
                papers[r["paper_id"]]=r
            elif kind=="edge":
                item=dict(target=r["dst"],predicate=r["kind"],props=r["props"])
                if r["src"]["type"]!="Paper":
                    item["source"]=r["src"]
                edges[r["props"]["paper_id"]].append(item)
    if kind!="done":
        raise ValueError("Incomplete snapshot")
    with db.connect() as c, graph.session() as s:
        for pid,p in papers.items():
            if p["graph_status"]!="READY":
                continue
            store(c,s,p,refs[pid],edges[pid],p["graph_version"],None)
            c.commit()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["backup","restore"])
    parser.add_argument("path",type=Path)
    args=parser.parse_args()
    (backup if args.action=="backup" else restore)(args.path)
