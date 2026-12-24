"""Hybrid search: filter and hydrate every candidate against the active SQL revision."""
import logging
import os
import re
from uuid import UUID

from . import db
from .vectors import LEVELS, dense, delete_revision, encoder, index_revision, manifest

log = logging.getLogger(__name__)
SECTION_TYPES = ("ABSTRACT", "INTRODUCTION", "RELATED_WORK", "METHOD", "EXPERIMENT", "RESULT",
                 "DISCUSSION", "LIMITATION", "CONCLUSION", "REFERENCES", "OTHER")
CONTENT_TYPES = ("TEXT", "MATH", "CODE", "TABLE", "ALGORITHM")
LISTS = {"section_types": SECTION_TYPES, "content_types": CONTENT_TYPES,
         "categories": (), "paper_ids": (), "section_ids": (), "authors": ()}
IDS = {"paper": "p.paper_id", "section": "s.section_id", "chunk": "c.chunk_id"}
TABLES = {"paper": "p", "section": "s", "chunk": "c"}
JOIN = " JOIN sections s ON s.paper_id=p.paper_id AND s.revision=p.active_revision"
FROM = {"paper": "papers p", "section": "papers p" + JOIN,
        "chunk": "papers p" + JOIN + " JOIN chunks c ON c.section_id=s.section_id"}


def validate(query, filters, top_k=10):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 2000 or "\x00" in query:
        raise ValueError("Query must contain 1–2000 characters")
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise ValueError("Invalid result limit")
    if filters is None:
        filters = {}
    if not isinstance(filters, dict) or filters.keys() - LISTS.keys() - {"year_from", "year_to", "primary_topic"}:
        raise ValueError("Unsupported filter")
    cleaned = {}
    for key, values in filters.items():
        if values is None:
            continue
        if key in LISTS:
            if not isinstance(values, list) or len(values) > 2000 or any(
                    not isinstance(x, str) or not 1 <= len(x.strip()) <= 500 or "\x00" in x
                    or LISTS[key] and x not in LISTS[key] for x in values):
                raise ValueError("Invalid filter " + key)
            if not values:
                continue
            values = list(dict.fromkeys(x.strip() for x in values))
            if key == "section_ids":
                values = [str(UUID(x)) for x in values]
        elif key == "primary_topic":
            if not isinstance(values, str) or not 1 <= len(values) <= 100 or "\x00" in values:
                raise ValueError("Invalid topic")
        elif type(values) is not int or not 1000 <= values <= 9999:
            raise ValueError("Invalid year")
        cleaned[key] = values
    if cleaned.get("year_from", 0) > cleaned.get("year_to", 9999):
        raise ValueError("Invalid year range")
    return cleaned


def _scope(level, filters):
    where = ["p.status='READY'", "p.active_revision IS NOT NULL"]
    params = []
    for key, clause in [
        ("paper_ids", "p.paper_id=ANY(%s)"), ("year_from", "p.year>=%s"), ("year_to", "p.year<=%s"),
        ("categories", "p.categories && %s::text[]"), ("primary_topic", "p.primary_topic=%s"),
        ("authors", """EXISTS (SELECT FROM jsonb_array_elements_text(p.authors) a(name),
              unnest(%s::text[]) f(term) WHERE strpos(lower(a.name), lower(f.term))>0)"""),
    ]:
        if key in filters:
            where.append(clause)
            params.append(filters[key])
    section, content = [], []
    for key, clause in [("section_types", "s.section_type=ANY(%s)"),
                        ("section_ids", "s.section_id=ANY(%s::uuid[])"),
                        ("content_types", "c.content_type=ANY(%s)")]:
        if key in filters:
            (content if key == "content_types" else section).append(clause)
            params.append(filters[key])
    if not section and (level != "paper" or content):
        section.append("s.section_type<>'REFERENCES'")
    if content and level != "chunk":
        section.append("EXISTS (SELECT FROM chunks c WHERE c.section_id=s.section_id AND " + content[0] + ")")
    else:
        section += content
    if level == "paper" and section:
        where.append("EXISTS (SELECT FROM sections s WHERE s.paper_id=p.paper_id AND "
                     "s.revision=p.active_revision AND " + " AND ".join(section) + ")")
    else:
        where += section
    return " AND ".join(where), params


def keyword(conn, level, query, filters, limit, *, relaxed=False):
    where, params = _scope(level, filters)
    table = TABLES[level]
    focus = {"paper": "p.title", "section": "s.heading_path", "chunk": "c.content"}[level]
    body = {"paper": "p.abstract", "section": "s.content", "chunk": "s.heading_path"}[level]
    fts = f"{table}.search_tsv @@ q"
    if level == "chunk":
        fts = "(" + fts + " OR c.section_id IN (SELECT h.section_id FROM sections h " \
              "WHERE h.search_tsv @@ q AND to_tsvector('simple', h.heading_path) @@ q))"
    # Exact punctuation-bearing names (e.g. C++) must not collapse onto single-letter tokens.
    if re.search(r"\w(?:\+\+|#)", query):
        fts = f"(strpos(lower({focus}),lower(term))>0 OR strpos(lower({body}),lower(term))>0)"
    if level == "paper":
        fts = f"({fts} OR lower(p.paper_id)=lower(term) OR lower(p.doi)=lower(term))"
    parser = "websearch_to_tsquery" if relaxed else "plainto_tsquery"
    rows = conn.execute(f"""
       SELECT {IDS[level]}::text AS id,p.active_revision AS revision
       FROM {FROM[level]}, (SELECT {parser}('simple',%s) AS q, %s::text AS term) args
       WHERE {where} AND {fts}
       ORDER BY (lower({focus})=lower(term)) DESC, ts_rank_cd({table}.search_tsv,q) DESC, id
       LIMIT %s""", [query, query, *params, limit]).fetchall()
    return [(r["id"], r["revision"]) for r in rows]


def question_terms(query):
    """Keep technical terms when a full natural-language question has no literal match."""
    skip = set("the what which who when where why how are was were have has for from that with used using this paper "
               "của trong một nào những các tại sao được cho hãy giải thích trình bày thông tin dùng".split())
    terms = dict.fromkeys(w for w in re.findall(r"\w{3,}",query.casefold()) if w not in skip)
    return " OR ".join(list(terms)[:16])


def _hydrate(conn, level, keys, filters):
    if not keys:
        return {}
    where, params = _scope(level, filters)
    fields = """p.paper_id,p.title AS paper_title,p.active_revision AS revision,p.authors,
                p.year,p.categories,p.primary_topic,p.source_url"""
    if level == "paper":
        fields += ",p.abstract AS content,p.doi,p.arxiv_id"
    else:
        fields += ",s.section_id::text,s.heading,s.heading_path,s.section_type,s.section_order"
        table = TABLES[level]
        fields += f",{table}.content,{table}.page_start,{table}.page_end"
        if level == "chunk":
            fields += ",c.chunk_id::text,c.content_type,c.token_count,c.chunk_order,c.content_hash,c.source_locator"
    cast = "text[]" if level == "paper" else "uuid[]"
    rows = conn.execute(f"""SELECT {IDS[level]}::text AS object_id,{fields}
        FROM {FROM[level]} WHERE {where} AND {IDS[level]}=ANY(%s::{cast})""",
        [*params, list({k[0] for k in keys})]).fetchall()
    return {(r["object_id"], r["revision"]): r for r in rows}


def fuse(branches, rows, k=60):
    hits = {}
    for source, branch in branches.items():
        rank = 0
        for key in dict.fromkeys(branch):
            if key not in rows:
                continue
            rank += 1
            hit = hits.setdefault(key, dict(rows[key], retrieval_sources=[], score=0.0))
            hit["score"] += 1 / (k + rank)
            hit["retrieval_sources"].append(source)
    return sorted(hits.values(), key=lambda r: -r["score"])


def _dense_scope(conn, level, filters):
    # Resolve metadata and child-existence predicates not represented by a parent payload.
    if ("authors" in filters or "primary_topic" in filters or
            level == "paper" and filters.keys() & {"section_ids", "section_types", "content_types"}):
        where, params = _scope("paper", filters)
        ids = conn.execute(f"SELECT p.paper_id FROM papers p WHERE {where}", params).fetchall()
        if not ids:
            return None
        filters = dict(filters, paper_ids=[r["paper_id"] for r in ids])
    if level == "section" and "content_types" in filters:
        where, params = _scope("section", filters)
        ids = conn.execute(f"SELECT s.section_id FROM {FROM[level]} WHERE {where}", params).fetchall()
        if not ids:
            return None
        filters = dict(filters, section_ids=[str(r["section_id"]) for r in ids])
    return filters


def hybrid(conn, level, query, filters, top_k, mode, cache, degraded):
    branches = {}
    if mode != "keyword" and "qdrant" not in degraded:
        scope = _dense_scope(conn, level, filters)
        if scope is not None:
            try:
                branches["dense"] = dense(level, query, scope,
                    max(top_k, int(os.getenv("DENSE_TOP_K", "30"))), cache)
            except Exception as exc:
                log.warning("Dense retrieval unavailable (%s)", type(exc).__name__)
                degraded.add("qdrant")
    if mode != "dense" or "qdrant" in degraded:
        try:
            with conn.transaction():
                branches["keyword"] = keyword(conn, level, query, filters,
                    max(top_k, int(os.getenv("LEXICAL_TOP_K", "30"))))
                if not branches["keyword"] and "qdrant" in degraded and not re.search(r"\w(?:\+\+|#)",query):
                    terms = question_terms(query)
                    if terms:
                        branches["keyword"] = keyword(conn,level,terms,filters,top_k,relaxed=True)
        except Exception as exc:
            if not branches:
                raise
            log.warning("Keyword retrieval unavailable (%s)", type(exc).__name__)
            degraded.add("keyword")
    keys = {k for branch in branches.values() for k in branch}
    rows = _hydrate(conn, level, keys, filters)
    hits = fuse(branches, rows, max(1, int(os.getenv("RRF_K", "60"))))[:top_k]
    log.info("Search %s branches=%s candidates=%d results=%d degraded=%s",
             level, list(branches), len(keys), len(hits), sorted(degraded))
    for r in hits:
        r.update(level=level, preview=(r["content"] or "")[:480])
    return hits


def graph_available(degraded):
    if os.getenv("GRAPH_ENABLED", "true").lower() not in ("true", "1", "yes"):
        return False
    try:
        from .graph import health
        if health():
            return True
    except Exception:
        pass
    degraded.add("neo4j")
    return False


def status(degraded):
    labels = {"neo4j": "Đồ thị chưa sẵn sàng.", "qdrant": "Chỉ tìm kiếm theo từ khóa.",
              "keyword": "Chỉ tìm kiếm theo ngữ nghĩa."}
    return dict(degraded=bool(degraded), degraded_components=sorted(degraded),
                warnings=[labels[x] for x in sorted(degraded)])


def search(level, query, filters=None, top_k=10, mode="hybrid"):
    if level not in LEVELS or mode not in ("hybrid", "keyword", "dense"):
        raise ValueError("Invalid search level or mode")
    filters = validate(query, filters, top_k)
    degraded = set()
    with db.connect() as conn:
        hits = hybrid(conn, level, query.strip(), filters, top_k, mode, {}, degraded)
    graph_available(degraded)
    return dict(query=query, level=level, results=hits, **status(degraded))
