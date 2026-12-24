"""Read-only end-to-end checks for a published sample or the complete corpus."""
from fastapi.testclient import TestClient
from src.structured.api import app
from src.structured.db import connect


def main():
    api = TestClient(app)
    health = api.get("/api/health").json()
    print(health, flush=True)
    assert health["ready"] and health["postgres"]
    with connect() as conn:
        item = conn.execute("""SELECT p.paper_id,title,year,categories,s.section_id,s.heading,s.content
          FROM papers p JOIN sections s ON s.paper_id=p.paper_id AND s.revision=p.active_revision
          WHERE status='READY' AND section_type='METHOD' AND length(s.content)>100
          AND year IS NOT NULL AND cardinality(categories)>0 ORDER BY p.paper_id,s.section_order LIMIT 1""").fetchone()
    assert item, "No published method section"
    pid = item["paper_id"]
    paper = api.get("/api/papers/"+pid).json()
    sid = str(item["section_id"])
    assert any(s["section_id"]==sid for s in paper["sections"])
    assert api.get("/api/sections/"+sid).json()["content"]==item["content"]
    scope = dict(paper_ids=[pid], categories=item["categories"][:1],
                 year_from=item["year"], year_to=item["year"])
    for level in ("paper","section","chunk"):
        if level != "paper":
            scope.update(section_types=["METHOD"],section_ids=[sid])
        query = item["title"] if level=="paper" else " ".join(item["content"].split()[:6])
        for mode in ("keyword","dense","hybrid"):
            r = api.post("/api/search",json=dict(level=level,mode=mode,query=query,filters=scope))
            r.raise_for_status()
            data = r.json()
            print(level,mode,len(data["results"]), data["degraded_components"], flush=True)
            assert not data["degraded"] and data["results"]
            for hit in data["results"]:
                assert hit["paper_id"]==pid and hit["year"]==item["year"]
                if level!="paper":
                    assert hit["section_id"]==sid and hit["section_type"]=="METHOD"
                assert hit["revision"]==paper["active_revision"]
    empty = api.post("/api/search",json=dict(query="data",filters={"year_to":1010}))
    assert empty.status_code==200 and empty.json()["results"]==[]
    if paper["graph_status"]=="READY":
        for path in ("/related","/citations"):
            api.get("/api/papers/"+pid+path).raise_for_status()
        graph = api.get("/api/graph/neighbors",params=dict(node_id=pid,depth=2,limit=5)).json()
        assert len(graph["edges"])<=5 and graph["nodes"]
        assert all(e["evidence"] for e in graph["edges"])
    print("OK",pid,sid)


if __name__ == "__main__":
    main()
