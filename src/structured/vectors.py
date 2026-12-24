"""Revision-specific Qdrant collections; never mix distinct E5 configurations."""
from functools import lru_cache
from hashlib import sha256
import json
import logging
import os
from uuid import NAMESPACE_URL, UUID, uuid5

import numpy as np

from config import EMBEDDING_MODEL

LEVELS = ("paper", "section", "chunk")
log = logging.getLogger(__name__)


def collection(level):
    return os.getenv(level.upper() + "_COLLECTION", level + "_index")


@lru_cache(maxsize=1)
def encoder():
    device = os.getenv("EMBEDDING_DEVICE", "cpu")
    if device == "cpu":
        from src.embeddings import _model
        return _model()
    import torch
    from sentence_transformers import SentenceTransformer
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    return SentenceTransformer(EMBEDDING_MODEL, device=device, local_files_only=True)


@lru_cache(maxsize=1)
def manifest():
    from huggingface_hub import snapshot_download
    from pathlib import Path
    model = encoder()
    revision = Path(snapshot_download(EMBEDDING_MODEL, local_files_only=True)).name
    details = dict(embedding_model_id=EMBEDDING_MODEL, revision=revision,
                   dimension=(model.get_embedding_dimension() if hasattr(model, "get_embedding_dimension")
                              else model.get_sentence_embedding_dimension()),
                   index_version=1, max_tokens=model.max_seq_length, normalized=True,
                   query_prefix="query: ", passage_prefix="passage: ", metric="Cosine")
    digest = sha256(json.dumps(details, sort_keys=True).encode()).hexdigest()
    return dict(details, embedding_config_hash=digest)


def _encode(texts, prefix):
    model = encoder()
    batch = max(1, int(os.getenv("EMBEDDING_BATCH_SIZE", "32")))
    while True:
        try:
            return model.encode([prefix + x for x in texts], batch_size=batch,
                                show_progress_bar=False, normalize_embeddings=True,
                                convert_to_numpy=True)
        except RuntimeError as exc:
            if batch == 1 or "out of memory" not in str(exc).lower():
                raise
            batch //= 2
            log.warning("Reducing E5 batch size to %d", batch)


@lru_cache(maxsize=1)
def client():
    from qdrant_client import QdrantClient
    return QdrantClient(url=os.getenv("QDRANT_URL", "http://127.0.0.1:6333"),
                        api_key=os.getenv("QDRANT_API_KEY") or None, check_compatibility=False,
                        timeout=int(os.getenv("QDRANT_TIMEOUT", "15")))


@lru_cache(maxsize=3)
def _ensure(name):
    from qdrant_client import models as m
    db, cfg = client(), manifest()
    key = cfg["embedding_config_hash"]
    if not db.collection_exists(name):
        db.create_collection(name, vectors_config={
            key: m.VectorParams(size=cfg["dimension"], distance=m.Distance.COSINE, on_disk=True)
        }, on_disk_payload=True, hnsw_config=m.HnswConfigDiff(on_disk=True))
    existing = db.get_collection(name)
    params = existing.config.params.vectors
    if not isinstance(params, dict) or key not in params or params[key].size != cfg["dimension"] or params[key].distance != m.Distance.COSINE:
        raise ValueError("E5 configuration mismatch; use new collection names and rebuild.")
    types = dict(paper_id="keyword", revision="keyword", categories="keyword", year="integer")
    if name != collection("paper"):
        types.update(section_id="keyword", section_type="keyword")
    if name == collection("chunk"):
        types.update(content_type="keyword")
    for field, kind in types.items():
        if field not in existing.payload_schema:
            db.create_payload_index(name, field_name=field, field_schema=m.PayloadSchemaType(kind))
    log.info("Qdrant %s: %s", name, cfg)


def point_id(level, obj, revision):
    return str(uuid5(NAMESPACE_URL, f"{obj}/{revision}")) if level == "paper" else str(obj)


def index_revision(conn, paper_id, revision, metadata=None):
    """Stream one paper's staged SQL rows, upserting idempotently before publish."""
    from qdrant_client import models as m
    paper = conn.execute("SELECT * FROM papers WHERE paper_id=%s", (paper_id,)).fetchone()
    paper = {**paper, **(metadata or {})}
    sections = conn.execute("""SELECT section_id,heading_path,section_type,content
        FROM sections WHERE paper_id=%s AND revision=%s ORDER BY section_order""",
                            (paper_id, revision)).fetchall()
    chunks = conn.execute("""SELECT c.section_id,c.chunk_id,c.content,c.content_type
        FROM chunks c JOIN sections s USING(section_id)
        WHERE s.paper_id=%s AND s.revision=%s ORDER BY s.section_order,c.chunk_order""",
                          (paper_id, revision)).fetchall()
    if not chunks:
        raise ValueError("Cannot publish a paper without chunks")
    for level in LEVELS:
        _ensure(collection(level))
    cfg = manifest()
    base = dict(paper_id=paper_id, revision=revision, year=paper.get("year"),
                categories=paper.get("categories") or [], **{k: cfg[k] for k in
                ("embedding_model_id", "index_version", "embedding_config_hash")})
    grouped = {}
    for c in chunks:
        grouped.setdefault(c["section_id"], []).append(c)
    title = paper["title"] + "\n" + (paper.get("abstract") or "")
    texts = [title]
    pending = []
    for s in sections:
        sid = s["section_id"]
        rows = grouped.get(sid)
        if not rows:
            continue
        heading = (s["heading_path"] or "").strip()
        prefix = heading + "\n" if heading else ""
        start = len(texts)
        texts.extend(prefix + c["content"] for c in rows)
        last = len(texts)
        full = prefix + (s["content"] or "")
        if len(rows) == 1 and full == texts[start]:
            direct = start
        elif full.strip() and len(encoder().tokenizer.encode(
                "passage: " + full, truncation=True, max_length=cfg["max_tokens"]+1)) <= cfg["max_tokens"]:
            direct = len(texts)
            texts.append(full)
        else:
            direct = None
        pending.append((s, start, last, direct))
    if len(encoder().tokenizer.encode("passage: " + title)) > cfg["max_tokens"]:
        log.warning("E5 paper input truncated: %s", paper_id)
    vectors = _encode(texts, "passage: ")
    points = {level: [] for level in LEVELS}

    def add(level, obj, vector, payload):
        points[level].append(m.PointStruct(id=point_id(level, obj, revision),
            vector={cfg["embedding_config_hash"]: vector.tolist()},
            payload=dict(base, object_id=str(obj), **payload)))

    add("paper", paper_id, vectors[0], {})
    for s, start, last, direct in pending:
        sid = s["section_id"]
        info = dict(section_id=str(sid), section_type=s["section_type"], heading_path=s["heading_path"])
        vector = vectors[direct] if direct is not None else vectors[start:last].mean(axis=0)
        add("section", sid, vector / max(np.linalg.norm(vector), 1e-12), info)
        for i, c in enumerate(grouped[sid], start):
            add("chunk", c["chunk_id"], vectors[i],
                dict(info, chunk_id=str(c["chunk_id"]), content_type=c["content_type"]))
    for level, rows in points.items():
        for offset in range(0, len(rows), 256):
            client().upsert(collection(level), points=rows[offset:offset+256], wait=True)
    return verify_revision(conn, paper_id, revision)


def _revision_filter(paper_id, revision):
    from qdrant_client import models as m
    return m.Filter(must=[m.FieldCondition(key=k, match=m.MatchValue(value=v))
                          for k,v in (("paper_id", paper_id), ("revision", revision))])


def verify_revision(conn, paper_id, revision):
    """Read back all staged point IDs and provenance before switching active_revision."""
    rows = conn.execute("""SELECT s.section_id,c.chunk_id FROM chunks c JOIN sections s USING(section_id)
        WHERE s.paper_id=%s AND s.revision=%s""", (paper_id, revision)).fetchall()
    if not rows:
        raise ValueError("NO_CHUNKS")
    expected = {"paper": {paper_id}, "section": {str(r["section_id"]) for r in rows},
                "chunk": {str(r["chunk_id"]) for r in rows}}
    scope = _revision_filter(paper_id, revision)
    for level, ids in expected.items():
        offset, seen = None, set()
        while True:
            points, offset = client().scroll(collection(level), scroll_filter=scope, limit=256,
                offset=offset, with_payload=["object_id", "embedding_config_hash"], with_vectors=False)
            for p in points:
                obj = p.payload.get("object_id")
                if (obj not in ids or str(p.id) != point_id(level, obj, revision)
                        or p.payload.get("embedding_config_hash") != manifest()["embedding_config_hash"]):
                    raise ValueError("INVALID_POINT")
                seen.add(obj)
            if offset is None:
                break
        if ids != seen:
            raise ValueError("MISSING_POINTS")
    return {level: len(ids) for level, ids in expected.items()}


def delete_revision(paper_id, revision):
    from qdrant_client import models as m
    scope = _revision_filter(paper_id, revision)
    for level in LEVELS:
        name = collection(level)
        if client().collection_exists(name):
            client().delete(name, points_selector=m.FilterSelector(filter=scope), wait=True)


def audit_vectors(conn):
    """Check a quiescent index by scrolling payloads in batches, without loading E5 or vectors."""
    from .search import FROM, IDS
    report = {}
    for level in LEVELS:
        name = collection(level)
        active = f"FROM {FROM[level]} WHERE p.status='READY' AND p.active_revision IS NOT NULL"
        if level == "section":
            active += " AND EXISTS (SELECT 1 FROM chunks ch WHERE ch.section_id=s.section_id)"
        expected = conn.execute("SELECT count(*) AS n " + active).fetchone()["n"]
        stats = dict(expected=expected, actual=0, missing=expected, orphan=0, invalid=0, examples=[])
        report[level] = stats
        if not client().collection_exists(name):
            stats["examples"].append("MISSING_COLLECTION")
            continue
        config = client().get_collection(name).config.params.vectors
        keys = set(config) if isinstance(config, dict) else set()
        expr = IDS[level]
        cast = "text[]" if level == "paper" else "uuid[]"
        extra = ",s.section_type,s.section_id::text" if level != "paper" else ""
        if level == "chunk":
            extra += ",c.content_type,c.chunk_id::text"
        sql = f"""SELECT {expr}::text AS object_id,p.paper_id,p.active_revision AS revision,
            p.categories,p.year {extra} {active} AND {expr}=ANY(%s::{cast})"""
        offset = None
        while True:
            points, offset = client().scroll(name, limit=512, offset=offset, with_vectors=False,
                                             with_payload=True)
            stats["actual"] += len(points)
            ids = []
            for point in points:
                obj = (point.payload or {}).get("object_id")
                if not isinstance(obj, str) or "\x00" in obj:
                    continue
                try:
                    ids.append(obj if level == "paper" else str(UUID(obj)))
                except ValueError:
                    continue
            rows = {r["object_id"]: r for r in conn.execute(sql, (ids,))}
            for point in points:
                data = point.payload or {}
                obj = data.get("object_id")
                row = rows.get(obj) if isinstance(obj, str) else None
                if not row or row["revision"] != data.get("revision"):
                    reason = "orphan"
                elif (str(point.id) != point_id(level, obj, row["revision"])
                      or any(data.get(k) != v for k, v in row.items())
                      or data.get("embedding_model_id") != EMBEDDING_MODEL
                      or str(data.get("embedding_config_hash")) not in keys):
                    reason = "invalid"
                else:
                    # Qdrant IDs are unique, so a matched expected point is counted once.
                    stats["missing"] -= 1
                    continue
                stats[reason] += 1
                if len(stats["examples"]) < 5:
                    stats["examples"].append(f"{reason}:{point.id}")
            if offset is None:
                break
    return report


def dense(level, query, filters, limit, cache):
    from qdrant_client import models as m
    must, exclude = [], []
    for field, key in (("paper_ids", "paper_id"), ("categories", "categories"),
                       ("section_ids", "section_id"), ("section_types", "section_type"),
                       ("content_types", "content_type")):
        if level == "paper" and key.startswith("section") or level != "chunk" and key == "content_type":
            continue
        if filters.get(field):
            must.append(m.FieldCondition(key=key, match=m.MatchAny(any=filters[field])))
    if filters.get("year_from") or filters.get("year_to"):
        must.append(m.FieldCondition(key="year", range=m.Range(
            gte=filters.get("year_from"), lte=filters.get("year_to"))))
    if level != "paper" and not filters.get("section_types") and not filters.get("section_ids"):
        exclude.append(m.FieldCondition(key="section_type", match=m.MatchValue(value="REFERENCES")))
    if "query" not in cache:
        cache["query"] = _encode([query], "query: ")[0].tolist()
    rows = client().query_points(collection(level), using=manifest()["embedding_config_hash"],
        query=cache["query"], query_filter=m.Filter(must=must, must_not=exclude),
        with_payload=True, limit=limit).points
    return [(p.payload["object_id"], p.payload["revision"]) for p in rows
            if str(p.id) == point_id(level, p.payload["object_id"], p.payload["revision"])]
