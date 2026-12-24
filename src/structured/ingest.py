"""Revision-safe import of V7's read-only corpus snapshot and explicit uploads."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from hashlib import sha256
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
import tempfile

from config import DATA_ROOT, PROJECT_ROOT, MAX_UPLOAD_BYTES, PARSER_VERSION
from src.library import CORPUS_INDEX
from . import db

ROOT = DATA_ROOT / "structured"
MANIFEST = Path(os.environ.get("CORPUS_MANIFEST", ROOT / "manifest.jsonl"))
VERSION = "section-e5-v2:" + PARSER_VERSION
FIELDS = ("paper_id", "arxiv_id", "arxiv_version", "doi", "title", "authors", "year",
          "abstract", "categories", "primary_topic", "source_path", "source_hash", "source_url")


def read_rows(path):
    with path.open(encoding="utf-8-sig") as src:
        for line in src:
            if line.strip():
                yield json.loads(line)


def scan(source=CORPUS_INDEX / "papers.jsonl", output=MANIFEST):
    """Interleave topics so a dry run includes multiple domains."""
    rows = {}
    seen = 0
    for p in read_rows(source):
        seen += 1
        aid = re.sub(r"v\d+$", "", p["arxiv_id"])
        pid = "arxiv:" + aid
        row = dict(paper_id=pid, arxiv_id=aid, arxiv_version=p["version"], doi=p["doi"],
                   authors=p["author_names"], categories=p["categories"], title=p["title"],
                   year=p["publication_year"], abstract=p["abstract"] or "",
                   primary_topic=p["corpus_primary_topic"], source_url=p["source_url"],
                   source_path=p["local_pdf_path"].replace("\\", "/"), source_hash=p["pdf_sha256"],
                   parsed_path=p["parsed_path"].replace("\\", "/"), parser_version=p["parser_version"],
                   metadata_path=Path(os.path.relpath(source,PROJECT_ROOT)).as_posix(),
                   source_format="PDF", existing_index_id=p["paper_id"])
        if pid not in rows or int(row["arxiv_version"][1:]) > int(rows[pid]["arxiv_version"][1:]):
            rows[pid] = row
    groups = defaultdict(list)
    for row in rows.values():
        groups[row["primary_topic"]].append(row)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output.parent, delete=False) as dest:
        for batch in zip_longest(*groups.values()):
            for row in batch:
                if row:
                    dest.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(dest.name, output)
    print(json.dumps(dict(discovered=seen, distinct_ids=len(rows),
                          hashes=len({r["source_hash"] for r in rows.values()}),
                          topics={k:len(v) for k,v in groups.items()})))


def revision_of(record):
    metadata = {k:record.get(k) for k in (*FIELDS, "parser_version")}
    return sha256((VERSION + json.dumps(metadata, sort_keys=True)).encode()).hexdigest()


def local_path(path):
    target = (PROJECT_ROOT / path).resolve()
    if not target.is_relative_to(DATA_ROOT.resolve()):
        raise ValueError("INVALID_SOURCE_PATH")
    if not target.is_file():
        raise FileNotFoundError("MISSING_SOURCE")
    return target


def read_pages(record):
    pdf = local_path(record["source_path"])
    if sha256(pdf.read_bytes()).hexdigest() != record["source_hash"]:
        raise ValueError("SOURCE_HASH_MISMATCH")
    if record.get("parsed_path"):
        folder = Path(record["parsed_path"])
        quality = json.loads(local_path(folder / "quality.json").read_text(encoding="utf-8"))
        pages = local_path(folder / "pages.jsonl")
        if (quality["pdf_sha256"] != record["source_hash"] or
                quality["files"]["pages.jsonl"] != sha256(pages.read_bytes()).hexdigest()):
            raise ValueError("PARSE_CACHE_MISMATCH")
        return list(read_rows(pages))
    import pymupdf
    from src.parser import parse_pdf
    with pymupdf.open(pdf) as doc:
        count = len(doc)
    return parse_pdf(pdf, count)[0]


def store(conn, sections, chunks):
    from psycopg.types.json import Jsonb
    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO sections(section_id,paper_id,revision,parent_section_id,heading,heading_path,
              section_type,section_order,content,page_start,page_end)
            VALUES (%(section_id)s,%(paper_id)s,%(revision)s,%(parent_section_id)s,%(heading)s,
              %(heading_path)s,%(section_type)s,%(section_order)s,%(content)s,%(page_start)s,%(page_end)s)
            ON CONFLICT(section_id) DO NOTHING
        """, sections)
        cursor.executemany("""
            INSERT INTO chunks(chunk_id,section_id,chunk_order,content,content_type,token_count,
              page_start,page_end,source_locator,content_hash)
            VALUES (%(chunk_id)s,%(section_id)s,%(chunk_order)s,%(content)s,%(content_type)s,
             %(token_count)s,%(page_start)s,%(page_end)s,%(source_locator)s,%(content_hash)s)
            ON CONFLICT(chunk_id) DO NOTHING
        """, ({**c,"source_locator":Jsonb(c["source_locator"])} for c in chunks))


def error_code(exc):
    # Do not expose DB parameters, secrets, PDF passages or URLs in progress logs.
    detail = str(exc)
    return type(exc).__name__ + (" " + detail if re.fullmatch("[A-Z_]{1,64}", detail) else "")


@contextmanager
def locked(conn, pid):
    conn.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))", (pid,))
    try:
        yield
    finally:
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (pid,))
        conn.commit()


def cleanup(conn, pid, rev, stages=("VECTOR_CLEANUP", "GRAPH_CLEANUP")):
    for stage in stages:
        try:
            db.job(conn, pid, rev, stage, "RUNNING")
            if stage == "VECTOR_CLEANUP":
                from .search import delete_revision
                delete_revision(pid, rev)
            else:
                from .graph import remove_paper
                remove_paper(pid, rev)
            db.job(conn, pid, rev, stage, "DONE")
        except Exception as exc:
            db.job(conn, pid, rev, stage, "FAILED", error_code(exc))
        conn.commit()


def retry_cleanup(conn):
    jobs = conn.execute("""SELECT paper_id,revision,stage FROM ingest_jobs
        WHERE status='FAILED' AND stage IN ('VECTOR_CLEANUP','GRAPH_CLEANUP')""").fetchall()
    for job in jobs:
        pid, rev, stage = job["paper_id"], job["revision"], job["stage"]
        with locked(conn, pid):
            row = conn.execute("SELECT active_revision,status FROM papers WHERE paper_id=%s",
                               (pid,)).fetchone()
            if row["status"] == "INACTIVE" or row["active_revision"] != rev:
                cleanup(conn,pid,rev,[stage])
            else:
                db.job(conn,pid,rev,stage,"SUPERSEDED")
                conn.commit()
    return len(jobs)


def ingest_one(conn, record, reactivate=False, through="publish", ready_only=False):
    from psycopg.types.json import Jsonb
    from .parser import structure
    pid = record["paper_id"]
    rev = revision_of(record)
    with locked(conn, pid):
        if ready_only and not conn.execute("""SELECT 1 FROM ingest_jobs WHERE paper_id=%s
                AND revision=%s AND stage='VECTOR_INDEX' AND status='DONE'""", (pid,rev)).fetchone():
            return "NOT_STAGED"
        conn.execute("""INSERT INTO papers(paper_id,title,source_path,source_hash)
          VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                     (pid,record["title"],record["source_path"],record["source_hash"]))
        old = conn.execute("SELECT active_revision,status FROM papers WHERE paper_id=%s", (pid,)).fetchone()
        if old["status"] == "INACTIVE" and not reactivate:
            return "INACTIVE"
        if old["status"] == "READY" and rev == old["active_revision"]:
            return "SKIPPED"
        conn.execute("UPDATE papers SET status='PROCESSING' WHERE paper_id=%s AND active_revision IS NULL", (pid,))
        done = {r["stage"] for r in conn.execute(
            "SELECT stage FROM ingest_jobs WHERE paper_id=%s AND revision=%s AND status='DONE'", (pid,rev))}
        previous = old["active_revision"]
        stage = "PARSE"
        try:
            if "STRUCTURE" not in done:
                db.job(conn, pid, rev, stage, "RUNNING")
                conn.commit()
                pages = read_pages(record)
                db.job(conn, pid, rev, stage, "DONE")
                stage = "STRUCTURE"
                db.job(conn, pid, rev, stage, "RUNNING")
                conn.commit()
                sections, chunks = structure(pages, pid, rev)
                store(conn, sections, chunks)
                db.job(conn, pid, rev, stage, "DONE")
                conn.commit()
            elif sha256(local_path(record["source_path"]).read_bytes()).hexdigest() != record["source_hash"]:
                raise ValueError("SOURCE_HASH_MISMATCH")
            if through == "structure":
                return "STRUCTURED"
            stage = "VECTOR_INDEX"
            reuse = False
            if ready_only or ("VECTOR_INDEX" in done and old["status"] != "INACTIVE"):
                from .vectors import verify_revision
                try:
                    verify_revision(conn,pid,rev)
                    reuse = True
                except ValueError:
                    if ready_only:
                        raise
            if not reuse:
                db.job(conn, pid, rev, stage, "RUNNING")
                conn.commit()
                from .search import index_revision
                index_revision(conn, pid, rev, metadata=record)
                db.job(conn, pid, rev, stage, "DONE")
                conn.commit()
            if through == "vector":
                return "INDEXED"
            stage = "PUBLISH"
            db.job(conn, pid, rev, stage, "RUNNING")
            conn.commit()
            values = {k:record.get(k) for k in FIELDS}
            values.update(authors=Jsonb(record.get("authors") or []), categories=record.get("categories") or [],
                          abstract=record.get("abstract") or "", revision=rev)
            conn.execute("""UPDATE papers SET arxiv_id=%(arxiv_id)s, arxiv_version=%(arxiv_version)s,
              doi=%(doi)s,title=%(title)s,abstract=%(abstract)s,authors=%(authors)s,
              year=%(year)s,categories=%(categories)s,primary_topic=%(primary_topic)s,
              source_path=%(source_path)s,source_hash=%(source_hash)s,source_url=%(source_url)s,
              graph_status='PENDING', graph_version=NULL, active_revision=%(revision)s,status='READY',
              updated_at=now() WHERE paper_id=%(paper_id)s""", values)
            db.job(conn, pid, rev, stage, "DONE")
            conn.commit()
        except Exception as exc:
            conn.rollback()
            db.job(conn, pid, rev, stage, "FAILED", error_code(exc))
            conn.execute("UPDATE papers SET status='FAILED' WHERE paper_id=%s AND active_revision IS NULL", (pid,))
            conn.commit()
            raise
        if previous and previous != rev:
            cleanup(conn, pid, previous)
        return "READY"


def upload(pdf: bytes, title: str, paper_id: str | None = None, **metadata) -> str:
    if not title.strip() or not pdf.startswith(b"%PDF-") or len(pdf) > MAX_UPLOAD_BYTES:
        raise ValueError("INVALID_UPLOAD")
    digest = sha256(pdf).hexdigest()
    pid = paper_id or "upload:" + digest
    if not re.fullmatch(r"upload:[A-Za-z0-9_.-]{1,96}", pid):
        raise ValueError("INVALID_UPLOAD_ID")
    with db.connect() as conn:
        existing = conn.execute("""SELECT paper_id FROM papers WHERE status='READY'
            AND source_hash=%s AND paper_id<>%s ORDER BY paper_id LIMIT 1""", (digest,pid)).fetchone()
        if existing:
            if paper_id:
                raise ValueError("PDF_ALREADY_PUBLISHED")
            return existing["paper_id"]
    target = ROOT / "uploads" / (digest + ".pdf")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with tempfile.NamedTemporaryFile("wb", dir=target.parent, delete=False) as dest:
            dest.write(pdf)
        os.replace(dest.name,target)
    row = dict({k:v for k,v in metadata.items() if k in FIELDS}, title=title, paper_id=pid, source_hash=digest,
               source_path=target.relative_to(PROJECT_ROOT).as_posix())
    with db.connect() as conn:
        ingest_one(conn, row, reactivate=True)
    return pid


def run(args):
    counts = Counter()
    with db.connect() as conn:
        ready = {}
        if args.resume:
            ready = {r["paper_id"]:r["active_revision"] for r in conn.execute(
                "SELECT paper_id,active_revision FROM papers WHERE status='READY'")}
            conn.commit()
        for row in read_rows(args.manifest):
            pid = row.get("paper_id")
            if args.paper_id and pid != args.paper_id:
                continue
            if ready.get(pid) == revision_of(row):
                counts["SKIPPED"] += 1
                continue
            for attempt in range(1 + int(os.getenv("INGEST_MAX_RETRIES", "2"))):
                try:
                    status = ingest_one(conn,row,reactivate=args.reactivate,through=args.through,
                                        ready_only=args.ready_only)
                    break
                except Exception as exc:
                    conn.rollback()
                    status = "FAILED"
                    print(pid,error_code(exc),flush=True)
                    if isinstance(exc,(ValueError,FileNotFoundError,KeyError)):
                        break
            counts[status] += 1
            if status != "SKIPPED":
                print(pid,status,dict(counts),flush=True)
            if args.limit and sum(counts.values()) - counts["SKIPPED"] >= args.limit:
                break
    print(dict(counts))


def status(conn, manifest=MANIFEST):
    if manifest.exists():
        current = {r["paper_id"]:r for r in conn.execute(
            "SELECT paper_id,status,active_revision FROM papers")}
        records = {r["paper_id"]:revision_of(r) for r in read_rows(manifest)}
        counts = Counter()
        for pid,rev in records.items():
            row = current.get(pid)
            if not row:
                counts["UNIMPORTED"] += 1
            elif row["status"] == "READY" and row["active_revision"] != rev:
                counts["ACTIVE_DIFFERENT_REVISION"] += 1
            else:
                counts[row["status"]] += 1
        print(json.dumps(dict(manifest=len(records),coverage=counts,other_papers=len(current.keys()-records.keys()))))
    for sql in (
        "SELECT status,graph_status,count(*) FROM papers GROUP BY 1,2",
        """SELECT count(distinct s.section_id) sections,count(c.chunk_id) chunks FROM papers p
           JOIN sections s ON s.paper_id=p.paper_id AND s.revision=p.active_revision
           LEFT JOIN chunks c USING(section_id) WHERE p.status='READY'""",
        """SELECT paper_id,revision,stage,attempts,error_summary FROM ingest_jobs WHERE status='FAILED'"""
    ):
        for row in conn.execute(sql):
            print(json.dumps(row))


def audit(conn, with_vectors=True):
    """Check active rows and references. Run when ingestion is idle."""
    checks = {
        "ready_without_chunks": """
            SELECT count(*) n FROM papers p WHERE p.status='READY' AND NOT EXISTS(
                SELECT 1 FROM sections s JOIN chunks c USING(section_id)
                WHERE s.paper_id=p.paper_id AND s.revision=p.active_revision)""",
        "untracked_sections": """
            SELECT count(*) n FROM sections s WHERE NOT EXISTS(
                SELECT 1 FROM ingest_jobs j WHERE j.paper_id=s.paper_id AND j.revision=s.revision
                AND j.stage='STRUCTURE' AND j.status='DONE')""",
        "unpublished_ready": """
            SELECT count(*) n FROM papers p WHERE p.status='READY' AND NOT EXISTS (
                SELECT 1 FROM ingest_jobs j WHERE j.paper_id=p.paper_id AND j.revision=p.active_revision
                AND j.stage='PUBLISH' AND j.status='DONE')""",
        "invalid_chunk_sources": """
            SELECT count(*) n FROM chunks c JOIN sections s USING(section_id)
            JOIN papers p ON p.paper_id=s.paper_id AND s.revision=p.active_revision
            WHERE p.status='READY' AND (c.page_start<1 OR c.page_end<c.page_start
            OR c.page_start<s.page_start OR c.page_end>s.page_end
            OR c.source_locator IS NULL OR (c.source_locator->>'page')::int IS DISTINCT FROM c.page_start
            OR length(c.content) IS DISTINCT FROM
              (c.source_locator->>'offset_end')::int - (c.source_locator->>'offset_start')::int
            OR encode(sha256(convert_to(c.content,'UTF8')),'hex')<>c.content_hash)""",
    }
    errors = {key:conn.execute(sql).fetchone()["n"] for key,sql in checks.items()}
    print(json.dumps(dict(sql_errors=errors)),flush=True)
    failed = any(errors.values())
    if with_vectors:
        from .vectors import audit_vectors
        counts = audit_vectors(conn)
        print(json.dumps(dict(vectors=counts)),flush=True)
        failed |= any(level[k] for level in counts.values() for k in ("missing","orphan","invalid"))
    return not failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    scan_cmd = commands.add_parser("scan")
    scan_cmd.add_argument("--input", type=Path, default=CORPUS_INDEX / "papers.jsonl")
    scan_cmd.add_argument("--output", type=Path, default=MANIFEST)
    commands.add_parser("init")
    commands.add_parser("retry-cleanup")
    commands.add_parser("status").add_argument("--manifest",type=Path,default=MANIFEST)
    commands.add_parser("audit").add_argument("--sql-only",action="store_true")
    commands.add_parser("inactivate").add_argument("--paper-id", required=True)
    commands.add_parser("reindex").add_argument("--paper-id")
    cmd = commands.add_parser("run")
    cmd.add_argument("--manifest", type=Path, default=MANIFEST)
    cmd.add_argument("--paper-id")
    cmd.add_argument("--limit", type=int)
    cmd.add_argument("--reactivate", action="store_true")
    cmd.add_argument("--through", choices=["structure","vector","publish"], default="publish")
    cmd.add_argument("--ready-only", action="store_true", help="Verify and publish staged vector revisions only")
    cmd.add_argument("--resume", action="store_true", help="Successful stages are always reused")
    args = parser.parse_args()
    if args.command == "scan":
        scan(args.input,args.output)
    elif args.command == "init":
        db.migrate()
    elif args.command == "run":
        run(args)
    else:
        with db.connect() as conn:
            if args.command == "status":
                status(conn,args.manifest)
            elif args.command == "retry-cleanup":
                print(json.dumps({"processed": retry_cleanup(conn)}))
            elif args.command == "audit":
                if not audit(conn,with_vectors=not args.sql_only):
                    raise SystemExit(1)
            elif args.command == "inactivate":
                with locked(conn,args.paper_id):
                    row = conn.execute("""UPDATE papers SET status='INACTIVE',updated_at=now()
                        WHERE paper_id=%s RETURNING active_revision""", (args.paper_id,)).fetchone()
                    conn.commit()
                    if row and row["active_revision"]:
                        cleanup(conn,args.paper_id,row["active_revision"])
            else:
                from .search import index_revision
                ids = conn.execute("""SELECT paper_id FROM papers WHERE status='READY'
                    AND (%s::text IS NULL OR paper_id=%s)""", (args.paper_id,args.paper_id)).fetchall()
                for row in ids:
                    pid = row["paper_id"]
                    with locked(conn,pid):
                        current = conn.execute("SELECT active_revision FROM papers WHERE paper_id=%s AND status='READY'",
                                               (pid,)).fetchone()
                        if current:
                            index_revision(conn,pid,current["active_revision"])


if __name__ == "__main__":
    main()
