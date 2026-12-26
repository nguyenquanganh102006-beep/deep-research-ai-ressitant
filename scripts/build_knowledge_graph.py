"""Build/retry the Neo4j index independently of search publication."""
import argparse
import json
import os
import time
from collections import Counter

from psycopg.types.json import Jsonb

from src.structured import db, graph
from src.structured.graph_extract import References, cached_rules, compact, edge, extract_llm, uid, version


class ExtractionPaused(Exception):
    pass


def resilient_extraction(paper, chunks):
    """Retry this paper from validated batch cache when the service is offline."""
    import httpx
    delay = 5
    while True:
        pending = []
        try:
            pending.extend(extract_llm(paper, chunks))
        except (ConnectionError, httpx.TransportError) as exc:
            print(json.dumps(dict(waiting_for="Ollama", paper=paper["paper_id"],
                                  reason=type(exc).__name__, retry_seconds=delay)), flush=True)
            for _ in range(delay):
                flag = os.getenv("KG_PAUSE_FILE")
                if flag and os.path.isfile(flag):
                    raise ExtractionPaused from exc
                time.sleep(1)
            delay = min(60, delay * 2)
        except Exception:
            yield from pending
            raise
        else:
            yield from pending
            return


def collect(conn, paper, resolver, catalog, llm):
    pid, rev = paper["paper_id"], paper["active_revision"]
    chunks = conn.execute("""SELECT c.chunk_id,c.section_id,c.content,s.paper_id,s.revision,s.section_type
        FROM sections s JOIN chunks c USING(section_id)
        WHERE s.paper_id=%s AND s.revision=%s AND s.section_type<>'REFERENCES'
        ORDER BY s.section_order,c.chunk_order""", (pid, rev)).fetchall()
    sections = conn.execute("""SELECT section_id,content FROM sections WHERE paper_id=%s
        AND revision=%s AND section_type='REFERENCES' ORDER BY section_order""", (pid, rev)).fetchall()
    conn.commit()
    refs = list(resolver.rows(paper, sections))
    edges = list(graph.authors(paper))
    for ref in refs:
        target = ref["target_paper_id"]
        if target:
            item = edge(paper, graph.paper_node(catalog[target]), "CITES", ref["reference_text"][:800], "reference")
            item["props"].update(section_id=ref["source_section_id"], citation_id=ref["citation_id"],
                                 edge_id=uid("CITES", ref["citation_id"], target))
            edges.append(item)
    edges.extend(cached_rules(paper, chunks))
    error = None
    if llm:
        try:
            edges.extend(resilient_extraction(paper, chunks))
        except ExtractionPaused:
            raise
        except Exception as exc:
            error = "LLM: " + type(exc).__name__
    if llm:
        from src.structured.graph_quality import reconcile
        edges = reconcile(paper, chunks, edges)
    by_id={str(ch["chunk_id"]):ch for ch in chunks}
    checked=[]
    for item in edges:
        props=item["props"]
        if props.get("chunk_id"):
            ch=by_id[props["chunk_id"]]
            if not graph.semantic_ok(item["predicate"],item.get("source"),item["target"],props,ch):
                continue
        checked.append(item)
    return refs,checked,error


def store(conn, session, paper, refs, edges, ver, error):
    pid, rev = paper["paper_id"], paper["active_revision"]
    if not conn.execute("""SELECT 1 FROM papers WHERE paper_id=%s AND status='READY'
                          AND active_revision=%s FOR UPDATE""", (pid, rev)).fetchone():
        db.job(conn,pid,rev,"GRAPH_INDEX","SUPERSEDED")
        return "SUPERSEDED"
    conn.execute("DELETE FROM citations WHERE source_paper_id=%s AND revision=%s", (pid,rev))
    with conn.cursor() as cur:
        cur.executemany("""INSERT INTO citations(citation_id,source_paper_id,revision,source_section_id,
            reference_text,target_arxiv_id,target_doi,target_paper_id,resolution_status,source_locator)
            VALUES (%(citation_id)s,%(source_paper_id)s,%(revision)s,%(source_section_id)s,
            %(reference_text)s,%(target_arxiv_id)s,%(target_doi)s,%(target_paper_id)s,
            %(resolution_status)s,%(source_locator)s)""",
            [dict(ref,source_locator=Jsonb(ref["source_locator"])) for ref in refs])
    session.execute_write(graph.replace, paper, edges, ver)
    status = "PARTIAL" if error else "READY"
    db.job(conn,pid,rev,"RULES","RULES_COMPLETED")
    llm_status = "LLM_PENDING" if ver.endswith(":rules") else "LLM_COMPLETED"
    if error:
        llm_status = "LLM_PARTIAL" if any(e["props"]["source_type"]=="llm_extraction" for e in edges) else "LLM_FAILED"
    db.job(conn,pid,rev,"LLM",llm_status,error)
    conn.execute("UPDATE papers SET graph_status=%s,graph_version=%s WHERE paper_id=%s", (status,ver,pid))
    db.job(conn,pid,rev,"GRAPH_INDEX",status,error)
    db.job(conn,pid,rev,"CITATIONS","READY" if refs else "NO_REFERENCES_PARSED")
    return status


def changed_references(conn,session,resolver):
    """Recheck only citation links after the active catalog changes, no model calls."""
    linked = {r["cid"] for r in session.run(
        "MATCH (:Research)-[r:CITES]->(:Research) RETURN r.citation_id AS cid")}
    changed = set()
    with conn.cursor(name="citation_scan") as cur:
        cur.execute("""SELECT c.source_paper_id,c.citation_id,c.reference_text,c.target_paper_id,c.resolution_status
            FROM citations c JOIN papers p ON p.paper_id=c.source_paper_id AND p.active_revision=c.revision
            WHERE p.status='READY' AND p.graph_status='READY'""")
        for row in cur:
            pid = row["source_paper_id"]
            if pid in changed:
                continue
            _,_,target,status = resolver.resolve(row["reference_text"])
            if target==pid:
                target,status = None,"UNRESOLVED"
            if (target!=row["target_paper_id"] or status!=row["resolution_status"]
                    or (target and str(row["citation_id"]) not in linked)):
                changed.add(pid)
    return changed


def build(limit=None, llm=False, rebuild=False, paper_id=None, refresh_citations=False):
    ver = version(llm) + (":quality2" if llm else "")
    counts = Counter()
    with db.connect() as conn, graph.session() as session:
        graph.init(session)
        # Snapshot only identity metadata. Chunks are streamed one paper at a time.
        rows = conn.execute("""SELECT paper_id,active_revision,arxiv_id,doi,title,year,authors,
            graph_status,graph_version FROM papers WHERE status='READY' ORDER BY paper_id""").fetchall()
        catalog = {p["paper_id"]:p for p in rows}
        resolver = References(rows)
        changed = changed_references(conn,session,resolver) if refresh_citations else set()
        conn.commit()
        if llm:
            # Reconcile previously extracted papers from cache before starting new inference.
            base = version(True)
            offline = {r["paper_id"] for r in conn.execute("""
                SELECT paper_id FROM ingest_jobs WHERE stage='LLM'
                AND status IN ('LLM_FAILED','LLM_PARTIAL')
                AND error_summary IN ('LLM: ConnectionError','LLM: ReadError')""")}
            rows.sort(key=lambda p: (p["graph_status"] != "PARTIAL", p["paper_id"] in offline,
                                     (p["graph_version"] or "").split(":quality")[0] != base))
        selected = [p for p in rows if (not paper_id or p["paper_id"]==paper_id) and
                    (rebuild or p["paper_id"] in changed or p["graph_status"]!="READY" or
                     (p["graph_version"]!=ver and (llm or not (p["graph_version"] or "").startswith(ver.split(":")[0]+":"))))][:limit]
        print(json.dumps(dict(selected=len(selected),active=len(rows),version=ver)), flush=True)
        for i, p in enumerate(selected,1):
            if (db_path:=os.getenv("KG_PAUSE_FILE")) and os.path.isfile(db_path):
                print("Paused between papers",flush=True)
                break
            pid, rev = p["paper_id"], p["active_revision"]
            last_error = None
            retries = max(0,min(3,int(os.getenv("INGEST_MAX_RETRIES","1"))))
            for attempt in range(retries+1):
                try:
                    db.job(conn,pid,rev,"GRAPH_INDEX","RUNNING")
                    conn.commit()
                    refs, edges, error = collect(conn,p,resolver,catalog,llm)
                    status = store(conn,session,p,refs,edges,ver,error)
                    conn.commit()
                    counts[status] += 1
                    counts["references"] += len(refs)
                    last_error = error
                    break
                except ExtractionPaused:
                    conn.rollback()
                    db.job(conn,pid,rev,"GRAPH_INDEX",p["graph_status"])
                    conn.commit()
                    print("Paused waiting for Ollama", flush=True)
                    return counts
                except Exception as exc:
                    conn.rollback()
                    last_error = type(exc).__name__
                    if attempt < retries:
                        time.sleep(.3)
                        continue
                    conn.execute("""UPDATE papers SET graph_status='FAILED'
                        WHERE paper_id=%s AND active_revision=%s""", (pid,rev))
                    db.job(conn,pid,rev,"GRAPH_INDEX","FAILED",last_error)
                    conn.commit()
                    if llm:
                        db.job(conn,pid,rev,"LLM","LLM_FAILED",last_error)
                        conn.commit()
                    counts["FAILED"] += 1
            if i%25==0 or last_error or i==len(selected):
                print(json.dumps(dict(done=i, paper_id=pid, error=last_error, counts=counts)),flush=True)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit",type=int)
    parser.add_argument("--paper-id")
    parser.add_argument("--llm",action="store_true",help="Supplement validated rules with local Ollama claims")
    parser.add_argument("--refresh-citations",action="store_true",
                        help="Also retry papers whose references changed after publication")
    parser.add_argument("--resume",action="store_true",help="Skip completed jobs (default)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pending-only",action="store_true",help="Skip completed jobs (default)")
    mode.add_argument("--rebuild",action="store_true")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("Expected a positive limit")
    try:
        totals = build(args.limit,args.llm,args.rebuild,args.paper_id,args.refresh_citations)
        print(json.dumps(graph.stats()))
        raise SystemExit(1 if totals["FAILED"] or totals["PARTIAL"] else 0)
    except Exception as exc:
        parser.exit(1,"Graph setup failed: " + type(exc).__name__ + "\n")
