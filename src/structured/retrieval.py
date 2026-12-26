"""Search intent is independent of V7's answer style. All evidence comes from active SQL rows."""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
import logging
import os
import re

from config import MODEL_NAME, NUM_CTX, NUM_PREDICT
from . import db, search

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievalPlan:
    intent: str
    primary_level: str
    section_hints: tuple
    content_hints: tuple
    use_graph: bool


def build_plan(query, mode="auto"):
    if mode not in ("auto", "detail", "paper", "section", "related", "graph"):
        raise ValueError("Invalid retrieval mode")
    q = query.casefold()
    sections = []
    content = []
    for pattern, kind in [
        (r"phương pháp|method|architecture|kiến trúc|algorithm|thuật toán|loss", "METHOD"),
        (r"kết quả|results?|evaluation", "RESULT"),
        (r"thực nghiệm|experimental|experiments?", "EXPERIMENT"),
        (r"hạn chế|giới hạn|limitation", "LIMITATION"),
        (r"abstract|tóm tắt", "ABSTRACT"),
        (r"kết luận|conclusion", "CONCLUSION"),
    ]:
        if re.search(pattern, q):
            sections.append(kind)
    if re.search(r"công thức|phương trình|formula|equation|loss|hàm mất mát", q):
        content.append("MATH")
    if re.search(r"mã giả|pseudocode|algorithm|thuật toán|code", q):
        content.extend(["ALGORITHM", "CODE"])
    if re.search(r"\b(?:bảng|table)\b", q):
        content.append("TABLE")
    if mode == "auto":
        if re.search(r"liên quan (?:tới|đến|với)|related papers|cites?|trích dẫn bài", q):
            mode = "related"
        elif re.search(r"(?:bài|paper|nghiên cứu|study|studies).{0,48}(?:sử dụng|dùng|đề xuất|giới thiệu|áp dụng|đánh giá trên|thử nghiệm trên|use[sd]?|address(?:es)?|mention(?:s)?|đề cập|giải quyết|baseline|propos(?:e|es|ed)|evaluated on|tested on)", q):
            mode = "graph"
        elif re.search(r"\b(?:section|phần|mục)\b", q) and not content:
            mode = "section"
        elif re.search(r"(?:paper|bài báo|nghiên cứu) nào|tìm (?:các )?(?:bài|paper)|which papers", q):
            mode = "paper"
        else:
            mode = "detail"
    level = {"related": "paper", "paper": "paper", "section": "section"}.get(mode, "chunk")
    return RetrievalPlan(mode.upper(), level, tuple(sections), tuple(content), mode in ("related", "graph"))


def _restrict(filters, key, ids):
    allowed = set(filters.get(key, []))
    values = list(dict.fromkeys(x for x in ids if not allowed or x in allowed))
    if not values:
        return None
    return {**filters, key: values}


def _graph_hits(query, filters, plan, parents, degraded):
    from . import graph
    limit = max(1, min(100, int(os.getenv("GRAPH_PAPER_LIMIT", "20"))))
    try:
        if plan.intent == "RELATED" and parents:
            return graph.find_related_papers(parents[0]["paper_id"], filters, limit)
        from .graph_query import parse,confirmed
        parsed=parse(query)
        hits=confirmed(parsed,filters,limit)
        if not hits and parsed["conditions"]:
            return graph.related_entities(parsed,filters,limit,set())
        return hits
    except Exception as exc:
        log.warning("Graph candidates unavailable (%s)", type(exc).__name__)
        degraded.add("neo4j")
        return []


def retrieve(conn, query, filters, plan, degraded, compare=False, abstracts=False):
    cache, branches = {}, {}
    seed = None
    claims = {}
    related_ids=set()
    if plan.intent=="RELATED" and len(filters.get("paper_ids",[]))==1 and not filters.get("section_ids"):
        seed=filters["paper_ids"][0]
        filters={k:v for k,v in filters.items() if k!="paper_ids"}
    def run(level="chunk", scope=filters, limit=30):
        if scope is None:
            return []
        return search.hybrid(conn, level, query, scope, limit, "hybrid", cache, degraded)

    branches["global"] = run()
    parents = []
    if plan.primary_level != "chunk":
        parents = run(plan.primary_level, limit=20)
        key = plan.primary_level + "_id"
        if parents:
            branches[plan.primary_level] = run(scope=_restrict(filters, key+"s", [p[key] for p in parents]))
    if compare and 1 < len(filters.get("paper_ids", [])) <= 10:
        for i, paper in enumerate(filters["paper_ids"]):
            branches[f"scope-{i}"] = run(scope={**filters, "paper_ids": [paper]}, limit=5)
            if abstracts and not filters.get("section_types"):
                branches[f"abstract-{i}"] = run(scope={**filters,"paper_ids":[paper],
                                                      "section_types":["ABSTRACT"]},limit=1)
    if search.graph_available(degraded) and plan.use_graph:
        papers = _graph_hits(query, filters, plan, [{"paper_id":seed}] if seed else parents, degraded)
        claims = {p["paper_id"]:p["matched_relations"] for p in papers if p.get("matched_relations")}
        related_ids={p["paper_id"] for p in papers if p.get("relation_status")=="GRAPH_RELATED"}
        if papers:
            scope = _restrict(filters, "paper_ids", [p["paper_id"] for p in papers])
            branches["graph"] = run(scope=scope)
            if scope:
                ids = [cid for p in papers for cid in p.get("evidence_ids", [])]
                if ids:
                    rows = conn.execute("""SELECT c.chunk_id::text AS chunk_id,s.revision FROM chunks c
                      JOIN sections s USING(section_id) WHERE c.chunk_id=ANY(%s::uuid[])""", (ids,)).fetchall()
                    evidence = search._hydrate(conn, "chunk", {(r["chunk_id"],r["revision"]) for r in rows}, scope)
                    branches["graph_evidence"] = [dict(r, retrieval_sources=["graph"]) for r in evidence.values()]
    # Re-check active revision after all calls, including optional graph/database round trips.
    ranked, provenance = {}, {}
    for branch, hits in branches.items():
        ranked[branch] = []
        for hit in hits:
            key = (hit["chunk_id"], hit["revision"])
            ranked[branch].append(key)
            provenance.setdefault(key, set()).update(hit["retrieval_sources"])
    records = search._hydrate(conn, "chunk", set(provenance), filters)
    hits = search.fuse(ranked, records, max(1, int(os.getenv("RRF_K", "60"))))
    for hit in hits:
        key = (hit["chunk_id"], hit["revision"])
        hit["retrieval_sources"] = sorted(set(hit["retrieval_sources"]) | provenance[key])
        if hit["content_type"] in plan.content_hints:
            hit["score"] *= 1.35
        if hit["section_type"] in plan.section_hints:
            hit["score"] *= 1.15
        relations=claims.get(hit["paper_id"],[])
        own=[r for r in relations if r["chunk_id"]==hit["chunk_id"]]
        if own and all((r["chunk_id"],r["revision"]) in records for r in relations):
            hit.update(relation_status="GRAPH_CONFIRMED",matched_relations=relations,
                       evidence_text=" ".join(r["evidence_text"] for r in own))
        else:
            hit.update(relation_status="GRAPH_RELATED" if hit["paper_id"] in related_ids else
                       "VECTOR_RELATED" if "dense" in hit["retrieval_sources"]
                       else "KEYWORD_RELATED",matched_relations=[])
    return sorted((h for h in hits if h["paper_id"]!=seed),
                  key=lambda h:(not h["matched_relations"],-h["score"],h["chunk_id"]))


@lru_cache(maxsize=2)
def tokenizer(model):
    from tokenizers import Tokenizer
    path = os.getenv("QWEN_TOKENIZER_FILE")
    if not path and model.casefold().startswith("qwen3.5"):
        from huggingface_hub import try_to_load_from_cache
        path = try_to_load_from_cache("Qwen/Qwen3.5-4B", "tokenizer.json")
    if isinstance(path, str):
        result = Tokenizer.from_file(path)
        result.no_truncation()
        return result
    log.warning("No matching tokenizer; using UTF-8 bytes as a conservative token bound")
    return None


def _diverse(hits):
    papers = {}
    for hit in hits:
        papers.setdefault(hit["paper_id"], []).append(hit)
    while any(papers.values()):
        for rows in papers.values():
            if rows:
                yield rows.pop(0)


def resolve_question(question, history):
    """Resolve short references in this thread. Never reuse previous answers as evidence."""
    from src.adaptive_qa import expand_request
    from src.chat_questions import resolve_followup
    past = []
    for h in (history or [])[-4:]:
        previous = resolve_followup(h["question"], past)
        past.append((expand_request(previous, past), h.get("answer"), h))
    return expand_request(resolve_followup(question, past), past)


def build_context(query, hits, style, model, history=()):
    from src.answer_synthesis import PROSE_LIMITS
    tok = tokenizer(model)
    def count(text):
        return len(tok.encode(text, add_special_tokens=False).ids) if tok else len(text.encode("utf-8"))
    # Reserve V7 system instructions, template overhead and output (see answer_synthesis + llm).
    output = 1300 if style in PROSE_LIMITS else 750 if style else max(NUM_PREDICT, 750)
    overhead = int(os.getenv("V7_PROMPT_RESERVE", "1050"))
    budget = NUM_CTX - output - overhead - count(query)
    # The current query already contains the resolved part of history; no raw thread is sent.
    seen, sources = set(), []
    candidates = _diverse(hits) if style in ("compare", "overview") else hits
    maximum = max(1, min(30, int(os.getenv("CONTEXT_MAX_CHUNKS", "8"))))
    for hit in candidates:
        if len(sources) >= maximum or budget <= 0:
            break
        if hit["content_hash"] in seen or not hit["content"].strip():
            continue
        content = hit["content"]
        # Dense/lexical duplicates and heavily overlapping fragments must not crowd out other papers.
        if any(content in s["content"] or s["content"] in content for s in sources
               if s["section_id"] == hit["section_id"]):
            continue
        source_id = "S" + str(len(sources)+1)
        cost = count(json.dumps({"id": source_id, "paper_title": hit["paper_title"][:150],
                                 "heading_path": hit["heading_path"][:180],
                                 "text": content}, ensure_ascii=False)) + 20
        if cost > budget:
            continue
        seen.add(hit["content_hash"])
        sources.append(dict(hit, source_id=source_id))
        budget -= cost
    return sources


def _single_pdf(conn, filters, evidence):
    """Only enable V7's full-page region reader for an explicitly unrestricted single PDF."""
    if (not evidence or len(filters.get("paper_ids", [])) != 1 or
            filters.keys() & {"section_types", "section_ids", "content_types"} or
            any(not x["page_start"] or not x["page_end"] for x in evidence)):
        return None
    from .ingest import local_path
    row = conn.execute("""SELECT source_path,source_hash FROM papers
        WHERE paper_id=%s AND active_revision=%s AND status='READY'""",
        (evidence[0]["paper_id"], evidence[0]["revision"])).fetchone()
    if row:
        try:
            path = local_path(row["source_path"])
            if sha256(path.read_bytes()).hexdigest() == row["source_hash"]:
                return path
        except OSError:
            pass
    return None


def generate(query, sources, style, hints, model, pdf=None, *, budgeted=True, by_paper=False):
    from src.answer_synthesis import synthesize
    from src.llm import answer_question
    from src.library import valid_citation_numbers
    if pdf and not style:
        native = [dict(s, section=s["heading_path"], type=s["content_type"].lower(),
                       structured_budgeted=budgeted) for s in sources]
        result = answer_question(query, native, model_name=model, calculation_pdf_path=pdf, qa_profile="v7")
        # V7 may read extra regions from the same PDF. Keep these separate from chunk evidence.
        boxes = result.get("table_evidence") or result.get("procedure_evidence") or {}
        regions = boxes.get("regions", [boxes] if boxes else [])
        for s in sources:
            s["cited"] = any(s["page_start"] <= n <= s["page_end"] for n in valid_citation_numbers(result))
        return dict(answer=result["answer"], citations=valid_citation_numbers(result),
                    citation_unit="page", regions=regions, sources=sources)
    numbered = [dict(s, page_start=i, page_end=i, section=s["heading_path"],
                     type=s["content_type"].lower(), structured_budgeted=budgeted)
                for i, s in enumerate(sources, 1)]
    if style:
        result = synthesize(query, style, numbered, model, hints=hints,
                            multi=len({s["paper_id"] for s in sources}) > 1, budgeted=budgeted,
                            by_paper=by_paper)
    else:
        result = answer_question(query, numbered, model_name=model, citation_unit="source")
    valid = valid_citation_numbers(result)
    for i, s in enumerate(sources, 1):
        s["cited"] = i in valid

    def cite(m):
        n = int(m.group(1))
        return f"[S{n}]" if n in valid else "[Chưa xác minh nguồn]"
    answer = re.sub(r"\[(?:Trang|Nguồn|Page)\s+(\d+)\]", cite, result["answer"], flags=re.I)
    return dict(answer=answer, sources=sources, citations=[f"S{n}" for n in valid], citation_unit="source")


def chat(question, filters=None, mode="auto", *, history=None, model_name=None):
    from src.intent_router import route
    model = model_name or MODEL_NAME
    filters = search.validate(question, filters)
    history = history or []
    query = resolve_question(question, history)
    from .graph_query import ranking, RANKING_NOTICE, NEGATIVE, notice
    if mode in ("auto","graph") and NEGATIVE.search(query) and (
            mode=="graph" or re.search(r"\b(?:papers?|studies|bài (?:báo|nào)|nghiên cứu nào)\b",query,re.I)):
        return dict(intent="GRAPH",answer_method="graph",model_name=model,answer=notice({"negative":True}),
                    sources=[],citations=[],citation_unit="source",**search.status(set()))
    if mode in ("auto","graph","detail") and len(filters.get("paper_ids",[]))!=1 and ranking(query) and (
            mode=="graph" or re.search(r"\b(?:mô hình|phương pháp|models?|methods?)\b",query,re.I)):
        return dict(intent="GRAPH",answer_method="graph",model_name=model,answer=RANKING_NOTICE,
                    sources=[],citations=[],citation_unit="source",**search.status(set()))
    plan = build_plan(query, mode)
    message=None
    if plan.intent=="GRAPH":
        from .graph_query import parse,notice
        try:
            message=notice(parse(query))
        except Exception:
            message="Không thể phân tích điều kiện đồ thị. Các nguồn chỉ dùng để tham khảo."
        style,hints="overview",()
    else:
        style, hints = route(query, model)
    group = mode == "detail" and len(filters.get("paper_ids", [])) > 1
    if group and not style:
        style = "overview"
    degraded = set()
    with db.connect() as conn:
        by_paper = group and style == "compare" and len(filters["paper_ids"]) <= 4
        hits = retrieve(conn, query, filters, plan, degraded, compare=group or style == "compare",
                        abstracts=by_paper)
        if group:
            if by_paper:
                hits.sort(key=lambda h:h["section_type"] != "ABSTRACT")
            hits = list(_diverse([h for h in hits if h["paper_id"] in filters["paper_ids"]]))
        sources = build_context(query, hits, style, model, history) if hits else []
        pdf = _single_pdf(conn, filters, sources)
    response = dict(intent=plan.intent, answer_method=style or "lookup", model_name=model,
                    sources=[], citations=[], **search.status(degraded))
    if plan.intent=="GRAPH":
        if message:
            response["warnings"].append(message)
        return graph_answer(query,sources,response,model,hints)
    if plan.intent=="RELATED":
        pdf=None
    if not sources:
        return dict(response, answer="Chưa tìm thấy đủ bằng chứng trong phạm vi đã chọn.")
    if style == "compare" and set(filters.get("paper_ids", [])) - {s["paper_id"] for s in sources}:
        return dict(response, answer="Chưa đủ bằng chứng cho từng bài được chọn để so sánh.", sources=sources)
    response.update(generate(query, sources, style, hints, model, pdf, by_paper=by_paper))
    log.info("Structured retrieval intent=%s evidence=%d degraded=%s", plan.intent, len(sources), sorted(degraded))
    return response


def graph_answer(query,sources,response,model,hints):
    present={s["chunk_id"] for s in sources}
    confirmed=[s for s in sources if s["matched_relations"] and
               all(r["chunk_id"] in present for r in s["matched_relations"])]
    related=[s for s in sources if not s["matched_relations"]]
    response.update(sources=related,citation_unit="source",answer_method="graph")
    if not confirmed:
        message="Chưa tìm thấy bài đáp ứng đầy đủ các quan hệ trong đồ thị."
        if "neo4j" in response["degraded_components"]:
            message="Đồ thị đang mất kết nối nên chưa thể xác nhận quan hệ."
        if related:
            message+=" Các đoạn bên dưới chỉ liên quan về nội dung."
        return dict(response,answer=message)
    # Only confirmed quotations enter generation. The evidence list remains available on LLM failure.
    prepared=[]
    for i,s in enumerate(confirmed,1):
        s["source_id"]=f"S{i}"
        s["cited"]=True
        labels=", ".join(r["predicate"]+" "+r["entity"] for r in s["matched_relations"]
                         if r["chunk_id"]==s["chunk_id"])
        prepared.append(dict(s,content=f'GRAPH_CONFIRMED {s["paper_id"]} {labels}\n{s["evidence_text"]}'))
    for i,s in enumerate(related,len(confirmed)+1):
        s["source_id"]=f"S{i}"
    lines=[]
    for pid in dict.fromkeys(s["paper_id"] for s in confirmed):
        group=[s for s in confirmed if s["paper_id"]==pid]
        refs=" ".join("["+s["source_id"]+"]" for s in group)
        labels=", ".join(r["predicate"]+" "+r["entity"] for r in group[0]["matched_relations"])
        lines.append(f'- **{group[0]["paper_title"]}** · {labels} {refs}')
    instruction=("Chỉ giải thích các quan hệ GRAPH_CONFIRMED có trích dẫn. Đồ thị chưa bao phủ mọi bài. "
                 "Hai quan hệ trong cùng bài có thể thuộc các thí nghiệm khác nhau. Không ghép kết quả giữa chúng. ")
    try:
        result=generate(instruction+query,prepared,"overview",hints,model)
        if result["citations"]:
            lines.extend(["",result["answer"]])
    except Exception as exc:
        log.warning("Graph explanation unavailable (%s)",type(exc).__name__)
        response["warnings"].append("Chưa thể tạo diễn giải. Đang hiển thị các quan hệ đã xác nhận.")
    response.update(answer="\n".join(lines),sources=confirmed+related,
                    citations=[s["source_id"] for s in confirmed])
    return response


def legacy_chat(question, filters=None, mode="auto", *, history=None, model_name=None):
    """Explicit operator rollback to V7's SQLite corpus. Fail closed on incompatible scope."""
    filters = search.validate(question, filters)
    ids = filters.get("paper_ids", [])
    topic = filters.get("primary_topic")
    if (mode not in ("auto", "detail") or filters.keys() - {"paper_ids", "primary_topic"}
            or len(ids) > 1 or ids and topic):
        raise ValueError("Phạm vi này cần chế độ tìm kiếm có cấu trúc.")
    from src.adaptive_qa import gather
    from src.corpus.index import search as corpus_search
    from src.intent_router import route
    from src.library import CORPUS_INDEX, corpus_record, corpus_pdf
    model = model_name or MODEL_NAME
    pid = ids[0] if ids else None
    query = resolve_question(question, history)
    style, hints = route(query, model)
    def lookup(q):
        return corpus_search(CORPUS_INDEX, q, paper_id=pid, topic=topic)
    hits = gather(query, style, lookup, multi=not pid, hints=hints, topic=topic)
    sources, pdf = [], None
    for hit in hits:
        if pid and hit["paper_id"] != pid:
            continue
        record = corpus_record(hit["paper_id"])
        path = corpus_pdf(record)
        if not path or topic and record.get("corpus_primary_topic") != topic:
            continue
        if not 1 <= hit["page_start"] <= hit["page_end"] <= record["page_count"]:
            continue
        if pid:
            pdf = path
        sources.append(dict(hit, paper_title=record["title"], source_id=f"S{len(sources)+1}",
                            heading_path=hit.get("section") or "", content_type=hit.get("type") or "TEXT",
                            source_url=record.get("source_url"), retrieval_sources=["legacy"]))
    result = dict(intent="LEGACY", answer_method=style or "lookup", model_name=model,
                  sources=[], citations=[], **search.status(set()))
    if not sources:
        return dict(result, answer="Chưa tìm thấy đủ bằng chứng trong phạm vi đã chọn.")
    result.update(generate(query, sources, style, hints, model, pdf, budgeted=False))
    return result
