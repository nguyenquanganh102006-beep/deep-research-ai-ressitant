"""Loopback HTTP interface. Streamlit shares these reads without an extra HTTP hop."""
import os
from typing import Literal
from uuid import UUID
from urllib.request import urlopen

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing_extensions import Annotated

from . import db, enabled, graph, search

app = FastAPI(title="DeepResearch", docs_url="/api/docs")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filters: dict = Field(default_factory=dict)


class Search(Request):
    query: Text
    level: Literal["paper", "section", "chunk"] = "paper"
    mode: Literal["hybrid", "dense", "keyword"] = "hybrid"
    limit: int = Field(10, ge=1, le=50)


class Turn(BaseModel):
    question: Text
    answer: str = Field("", max_length=8000)


class Chat(Request):
    question: Text
    history: list[Turn] = Field(default_factory=list, max_length=4)
    mode: Literal["auto", "paper", "section", "detail", "related", "graph"] = "auto"


@app.exception_handler(ValueError)
async def bad_input(request, exc):
    return JSONResponse({"detail":"Kiểm tra câu hỏi và bộ lọc."}, status_code=422)


@app.exception_handler(Exception)
async def unavailable(request, exc):
    return JSONResponse({"detail":"Dịch vụ chưa sẵn sàng."}, status_code=503)


@app.get("/api/health")
def health():
    services = {}
    try:
        with db.connect() as conn:
            services["ready"] = conn.execute("SELECT count(*) n FROM papers WHERE status='READY' AND active_revision IS NOT NULL").fetchone()["n"]
            services["graph_coverage"] = {r["graph_status"]:r["n"] for r in conn.execute(
                "SELECT graph_status,count(*) n FROM papers WHERE status='READY' GROUP BY graph_status")}
        services["postgres"] = True
    except Exception:
        services["postgres"] = False
    for key, url in [("qdrant", os.getenv("QDRANT_URL","http://localhost:6333")+"/readyz"),
                     ("ollama", os.getenv("OLLAMA_HOST","http://127.0.0.1:11434")+"/api/tags")]:
        try:
            with urlopen(url, timeout=2) as response:
                services[key] = response.status == 200
        except Exception:
            services[key] = False
    try:
        services["neo4j"] = graph.health()
    except Exception:
        services["neo4j"] = False
    return dict(services, mode="structured" if enabled() else "legacy",
                degraded=not all(services.values()))


@app.post("/api/search")
def find(req: Search):
    result = search.search(req.level, req.query, req.filters, req.limit, req.mode)
    for hit in result["results"]:
        hit.pop("content", None)
    return result


@app.post("/api/chat")
def ask(req: Chat):
    from .retrieval import chat, legacy_chat
    filters = search.validate(req.question, req.filters)
    return (chat if enabled() else legacy_chat)(req.question, filters, req.mode,
                                                history=[t.model_dump() for t in req.history])


@app.get("/api/papers/{paper_id}")
def paper(paper_id: str):
    with db.connect() as conn:
        row = conn.execute("""SELECT paper_id,title,abstract,authors,year,categories,arxiv_id,doi,
            source_url,active_revision,graph_status FROM papers WHERE paper_id=%s
            AND status='READY' AND active_revision IS NOT NULL""", (paper_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy bài.")
        row["sections"] = conn.execute("""SELECT section_id::text,heading,heading_path,section_type,
            parent_section_id,page_start,page_end FROM sections WHERE paper_id=%s AND revision=%s
            ORDER BY section_order""", (paper_id,row["active_revision"])).fetchall()
        return row


@app.get("/api/sections/{section_id}")
def section(section_id: UUID):
    with db.connect() as conn:
        row = conn.execute("""SELECT s.section_id,s.paper_id,s.heading_path,s.section_type,s.content,
            s.page_start,s.page_end,s.revision,p.title,p.source_url FROM sections s JOIN papers p
            ON p.paper_id=s.paper_id AND p.active_revision=s.revision
            WHERE p.status='READY' AND s.section_id=%s""",(section_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy phần này.")
        return row


Limit = Annotated[int, Query(ge=1, le=50)]


@app.get("/api/papers/{paper_id}/related")
def related(paper_id: str, limit: Limit = 20):
    paper(paper_id)
    return graph.find_related_papers(paper_id, limit=limit)


@app.get("/api/papers/{paper_id}/citations")
def citations(paper_id: str, direction: Literal["incoming","outgoing"]="outgoing", limit: Limit=20):
    paper(paper_id)
    return graph.get_citations(paper_id, direction=direction, limit=limit)


@app.get("/api/graph/entities")
def entities(query: Text, limit: Limit=20):
    return graph.entities(query, limit=limit)


@app.get("/api/graph/neighbors")
def neighbors(node_id: Text, depth: Annotated[int, Query(ge=1,le=2)]=1, limit: Limit=50):
    return graph.neighbors(node_id,depth=depth,limit=limit)

class Condition(Request):
    predicate: Literal["USES","PROPOSES","EVALUATED_ON","ADDRESSES","BASELINE","MENTIONS"]
    entity_id: Text


class GraphSearch(Request):
    query: Text
    operator: Literal["AND","OR"]="AND"
    conditions: list[Condition]=Field(default_factory=list,max_length=8)
    limit: int=Field(10,ge=1,le=50)


@app.post("/api/graph/search")
def graph_search(req: GraphSearch):
    from .graph_query import parse, confirmed, explicit_condition, notice, NEGATIVE, ranking
    filters=search.validate(req.query,req.filters)
    result=search.search("chunk",req.query,filters,req.limit,"hybrid")
    hits=[]
    neighbors=[]
    plan=dict(operator=req.operator,conditions=[dict(predicate=c.predicate,entity_id=c.entity_id) for c in req.conditions])
    if "neo4j" not in result["degraded_components"]:
        try:
            if req.conditions and not NEGATIVE.search(req.query) and not ranking(req.query):
                plan["conditions"]=[explicit_condition(c.predicate,c.entity_id) for c in req.conditions]
            else:
                plan=parse(req.query)
            if notice(plan):
                result["warnings"].append(notice(plan))
            hits=confirmed(plan,filters,req.limit)
            if plan["conditions"]:
                neighbors=graph.related_entities(plan,filters,req.limit,{h["paper_id"] for h in hits})
        except ValueError:
            raise
        except Exception:
            result.update(search.status(set(result["degraded_components"])|{"neo4j"}))
    ids={h["paper_id"] for h in hits}
    related=[]
    for item in neighbors:
        ids.add(item["paper_id"])
        related.append(dict(item,paper_title=item["title"]))
    for row in result.pop("results"):
        if row["paper_id"] in ids:
            continue
        ids.add(row["paper_id"])
        row["relation_status"]="VECTOR_RELATED" if "dense" in row["retrieval_sources"] else "KEYWORD_RELATED"
        row.pop("content",None)
        related.append(row)
    return dict(result,plan=plan,confirmed=hits,related=related)
