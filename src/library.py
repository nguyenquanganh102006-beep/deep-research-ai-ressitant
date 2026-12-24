"""Read-only access to the local catalog and corpus snapshots."""

import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from config import DATA_ROOT, PROJECT_ROOT

CATALOG_DB = Path(os.getenv("DEEPRESEARCH_CATALOG_DB", DATA_ROOT / "catalog" / "v1" / "catalog.sqlite"))
CORPUS_INDEX = Path(os.getenv("DEEPRESEARCH_CORPUS_INDEX", DATA_ROOT / "corpus" / "index" / "v1"))


def open_snapshot(path: Path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def search_catalog(query: str, limit: int = 20) -> list[dict]:
    query = query.strip()
    if re.match(r"^https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/", query, re.I):
        query = re.split(r"[?#]", query, maxsplit=1)[0].rstrip("/").split("/", 4)[-1]
    query = re.sub(r"\.pdf$", "", query, flags=re.I)
    terms = re.findall(r"\w+", query)[:24]
    if not terms or limit <= 0:
        return []
    key = query.lower().removeprefix("https://doi.org/")
    paper_id = re.sub(r"v\d+$", "", key.removeprefix("arxiv:"))
    expression = " AND ".join(f'"{term}"' for term in terms)
    limit = min(limit, 100)
    with closing(open_snapshot(CATALOG_DB)) as db:
        rows = db.execute(
            "SELECT metadata_json FROM works WHERE paper_id=? OR normalized_doi=? "
            "ORDER BY paper_id LIMIT ?",
            ("arxiv:" + paper_id, key, limit),
        ).fetchall()
        if not rows:
            # Keep the best catalog matches, but also look for matching titles
            # among indexed papers before cutting the list to the requested size.
            local = []
            try:
                with closing(open_snapshot(CORPUS_INDEX / "search.sqlite")) as corpus:
                    local = [key for key, in corpus.execute("SELECT paper_id FROM papers")]
            except (OSError, sqlite3.Error):
                pass
            preferred = []
            if local and len(local) < db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 1:
                placeholders = ",".join("?" for _ in local)
                preferred = db.execute(
                    "SELECT w.paper_id, w.metadata_json FROM search JOIN works w ON w.paper_id=search.paper_id "
                    f"WHERE search MATCH ? AND w.paper_id IN ({placeholders}) "
                    "ORDER BY bm25(search,0,2,1), w.paper_id LIMIT ?",
                    (f"title : ({expression})", *local, limit),
                ).fetchall()
            ranked = db.execute(
                "SELECT w.paper_id, w.metadata_json FROM search JOIN works w ON w.paper_id=search.paper_id "
                "WHERE search MATCH ? ORDER BY bm25(search,0,2,1), w.paper_id LIMIT ?",
                (expression, limit),
            ).fetchall()
            merged = dict(preferred + ranked)
            return [json.loads(payload) for payload in list(merged.values())[:limit]]
    return [json.loads(payload) for payload, in rows]


def available_papers(results):
    """Resolve one catalog result page with a single read-only query."""
    titles = {paper["paper_id"]: paper["title"] for paper in results}
    if not titles:
        return {}
    placeholders = ",".join("?" for _ in titles)
    with closing(open_snapshot(CORPUS_INDEX / "search.sqlite")) as db:
        rows = db.execute(
            f"SELECT paper_id, metadata_json FROM papers WHERE paper_id IN ({placeholders})",
            tuple(titles),
        )
        records = {key: json.loads(raw) for key, raw in rows}
    return {key: (title, path) for key, title in titles.items()
            if (path := corpus_pdf(records.get(key))) is not None}


def corpus_record(paper_id: str) -> dict | None:
    with closing(open_snapshot(CORPUS_INDEX / "search.sqlite")) as db:
        row = db.execute("SELECT metadata_json FROM papers WHERE paper_id=?", (paper_id,)).fetchone()
    return json.loads(row[0]) if row else None

def corpus_pdf(record: dict | None) -> Path | None:
    if not record or not record.get("local_pdf_path"):
        return None
    source = (PROJECT_ROOT / record["local_pdf_path"]).resolve()
    root = (DATA_ROOT / "corpus").resolve()
    if not source.is_relative_to(root) or not source.is_file():
        return None
    return source


def number_corpus_sources(matches: list[dict]) -> tuple[list[dict], dict[int, dict]]:
    """Assign a unique citation number to each retrieved chunk."""
    numbered = []
    sources = {}
    for chunk in matches:
        record = corpus_record(chunk["paper_id"])
        pdf = corpus_pdf(record)
        if pdf is None:
            continue
        start, end = int(chunk["page_start"]), int(chunk["page_end"])
        if not 1 <= start <= end <= record["page_count"]:
            continue
        number = len(numbered) + 1
        sources[number] = dict(pdf=pdf, start=start, end=end, paper_id=chunk["paper_id"],
                               title=record.get("title") or chunk["paper_id"])
        numbered.append(dict(chunk, page_start=number, page_end=number))
    return numbered, sources


def valid_citation_numbers(result: dict) -> list[int]:
    """Return cited identifiers that were actually included in the model context."""
    return sorted(set(result.get("citations", [])) & set(result.get("evidence_pages", [])))


def download_arxiv_pdf(paper_id: str, max_bytes: int) -> bytes:
    """Fetch only a selected arXiv identifier, within the upload size budget."""
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    match = re.fullmatch(r"arxiv:([0-9]{4}\.[0-9]{4,5}|[a-zA-Z.-]+/[0-9]{7})", paper_id)
    if not match:
        raise ValueError("Mã arXiv không hợp lệ.")
    request = Request("https://arxiv.org/pdf/" + match[1],
                      headers={"User-Agent": "DeepResearchLite/1.0", "Accept": "application/pdf"})
    try:
        with urlopen(request, timeout=35) as response:
            data = response.read(max_bytes + 1)
    except HTTPError as exc:
        raise ValueError(f"arXiv chưa cung cấp được PDF (HTTP {exc.code}). Hãy thử lại sau.") from exc
    except OSError as exc:
        raise ValueError("Không kết nối được với arXiv. Hãy kiểm tra mạng hoặc tải PDF thủ công.") from exc
    if len(data) > max_bytes:
        raise ValueError(f"PDF vượt giới hạn {max_bytes // (1024 * 1024)} MB.")
    if b"%PDF-" not in data[:1024]:
        raise ValueError("arXiv không trả về tệp PDF. Hãy mở bài gốc để kiểm tra.")
    return data


def browse_papers(corpus: bool, query: str, topic: str, year: int | None, page: int, size: int = 6):
    """Page over metadata only. Never search PDF chunks in the browser."""
    path = CORPUS_INDEX / "search.sqlite" if corpus else CATALOG_DB
    table = "papers" if corpus else "works"
    topic_col = "json_extract(metadata_json,'$.corpus_primary_topic')" if corpus else "primary_topic"
    year_col = "json_extract(metadata_json,'$.publication_year')" if corpus else "publication_year"
    clauses, args = [], []
    if topic:
        clauses.append(topic_col + " = ?")
        args.append(topic)
    if year:
        clauses.append(year_col + " = ?")
        args.append(year)
    term = re.sub(r"^(?:https?://(?:www\.)?arxiv.org/(?:abs|pdf)/|arxiv:|https?://doi.org/)", "", query.strip(), flags=re.I)
    term = re.sub(r"\.pdf$", "", term, flags=re.I)
    if re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v\d+)?", term):
        clauses.append("paper_id = ?")
        args.append("arxiv:" + re.sub(r"v\d+$", "", term))
    elif term.startswith("10.") and "/" in term:
        doi = "lower(json_extract(metadata_json,'$.doi'))" if corpus else "normalized_doi"
        clauses.append(doi + " = ?")
        args.append(term.lower())
    elif term:
        words = re.findall(r"\w+", term)[:24]
        if not words:
            return 0, []
        if corpus:
            for word in words:
                clauses.append("instr(lower(json_extract(metadata_json,'$.title') || ' ' || coalesce(json_extract(metadata_json,'$.abstract'),'')), ?) > 0")
                args.append(word.lower())
        else:
            clauses.append("paper_id IN (SELECT paper_id FROM search WHERE search MATCH ?)")
            args.append(" AND ".join(f'"{word}"' for word in words))
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with closing(open_snapshot(path)) as db:
        count = db.execute(f"SELECT count(*) FROM {table}" + where, args).fetchone()[0]
        rows = db.execute(f"SELECT metadata_json FROM {table}" + where +
                          " ORDER BY paper_id DESC LIMIT ? OFFSET ?",
                          [*args, size, page * size]).fetchall()
        return count, [json.loads(row[0]) for row in rows]


def publication_years(corpus: bool):
    path = CORPUS_INDEX / "search.sqlite" if corpus else CATALOG_DB
    sql = ("SELECT DISTINCT json_extract(metadata_json,'$.publication_year') FROM papers"
           if corpus else "SELECT DISTINCT publication_year FROM works")
    with closing(open_snapshot(path)) as db:
        return [year for year, in db.execute(sql + " ORDER BY 1 DESC") if year]
