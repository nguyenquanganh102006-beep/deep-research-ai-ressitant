"""Read-only graph coverage and source integrity check, bounded memory."""
import json
from collections import Counter

from src.structured import db, graph


def audit():
    counts, invalid = Counter(), []
    linked = set()
    claims=Counter()
    methods=Counter()
    with db.connect() as conn, graph.session() as s:
        ready = {p["paper_id"] for p in conn.execute(
            """SELECT paper_id FROM papers WHERE status='READY' AND graph_status IN ('READY','PARTIAL')""")}
        indexed = {r["id"] for r in s.run("MATCH (p:Research:Paper) RETURN p.id AS id")}
        result = s.run("""MATCH (a:Research)-[r]->(b:Research)
            RETURN properties(a) AS src,properties(b) AS dst,properties(r) AS props,type(r) AS kind""")
        while records := result.fetch(300):
            rows = [r.data() for r in records]
            valid = {r["props"]["edge_id"] for r in graph._checked(rows,conn,include_review=True)}
            for r in rows:
                key = r["props"]["edge_id"]
                if key not in valid:
                    invalid.append(key)
                else:
                    counts[r["kind"]] += 1
                    claims[r["props"].get("claim_status","UNSPECIFIED")]+=1
                    methods[r["props"]["source_type"]]+=1
                    if r["kind"] == "CITES":
                        linked.add(r["props"]["citation_id"])
        expected = {str(r["citation_id"]) for r in conn.execute("""
            SELECT citation_id FROM citations c
            JOIN papers p ON p.paper_id=c.source_paper_id AND p.active_revision=c.revision
            JOIN papers t ON t.paper_id=c.target_paper_id
            WHERE p.status='READY' AND t.status='READY' AND c.resolution_status='RESOLVED'""")}
        references = conn.execute("""SELECT resolution_status,count(*) AS n FROM citations c
            JOIN papers p ON p.paper_id=c.source_paper_id AND p.active_revision=c.revision
            WHERE p.status='READY' GROUP BY resolution_status""").fetchall()
        jobs = {r["status"]:r["n"] for r in conn.execute("""
            SELECT j.status,count(*) AS n FROM ingest_jobs j JOIN papers p USING(paper_id)
            WHERE p.active_revision=j.revision AND p.status='READY' AND j.stage IN ('RULES','LLM')
            GROUP BY j.status""")}
        for status in ("RULES_COMPLETED","LLM_COMPLETED","LLM_PENDING","LLM_PARTIAL","LLM_FAILED"):
            jobs.setdefault(status,0)
        progress = conn.execute("""SELECT graph_status,graph_version,count(*) AS n FROM papers
            WHERE status='READY' GROUP BY graph_status,graph_version""").fetchall()
    return dict(active_indexed=len(ready & indexed), missing_paper_nodes=sorted(ready-indexed),
                claim_status=claims,source_types=methods,extraction=jobs,graph_status=progress, citations=references, valid_edges=counts,
                missing_citation_edges=len(expected-linked),
                invalid_stored_edges=len(invalid), invalid_sample=invalid[:10])


if __name__ == "__main__":
    report = audit()
    print(json.dumps(report))
    raise SystemExit(int(bool(report["missing_paper_nodes"] or report["invalid_stored_edges"]
                             or report["missing_citation_edges"])))
