"""Upload, parse, chunk, embed and persist one PDF by its SHA-256 digest."""

from __future__ import annotations

import hashlib
import json
import importlib.metadata
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

from config import (
    EMBEDDING_MODEL,
    CHUNK_TARGET_WORDS, CHUNK_MAX_WORDS, CHUNK_OVERLAP_WORDS,
    MAX_UPLOAD_BYTES,
    PARSER_VERSION,
    SCAN_OCR_LANGUAGE,
    SCAN_OCR_TESSDATA,
)
from src.chunker import create_chunks
from src.embeddings import embed_passages, embedding_fingerprint
from src.metrics import capture_resource_metrics
from src.parser import PDFValidationError, parse_pdf, validate_pdf
from src.storage import paper_dir, read_json, utc_now_iso, write_json, write_text


class IngestionError(RuntimeError):
    def __init__(self, message: str, document_id: str | None = None):
        super().__init__(message)
        self.document_id = document_id


def ingest_pdf_bytes(data: bytes, filename: str, *, max_pages: int | None = None) -> tuple[dict[str, Any], bool]:
    clean_name = _safe_filename(filename)
    if not data:
        raise PDFValidationError("File tải lên đang rỗng.")
    if len(data) > MAX_UPLOAD_BYTES:
        size_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise PDFValidationError(f"File vượt giới hạn {size_mb} MB.")
    info = validate_pdf(data, clean_name, max_pages=max_pages)
    document_id = hashlib.sha256(data).hexdigest()
    directory = paper_dir(document_id)
    metadata_path = directory / "metadata.json"
    ingestion_fingerprint = _ingestion_fingerprint()
    if metadata_path.exists():
        try:
            existing = read_json(metadata_path)
            required = [
                directory / "source.pdf",
                directory / "pages.json",
                directory / "parsed.md",
                directory / "chunks.json",
                directory / "embeddings.npy",
            ]
            if (
                existing.get("parse_status") in {"ok", "warning"}
                and existing.get("parser_version") == PARSER_VERSION
                and existing.get("ingestion_fingerprint") == ingestion_fingerprint
                and not existing.get("ocr_failed_pages")
                and existing.get("embedding_model") == EMBEDDING_MODEL
                and existing.get("embedding_fingerprint") == embedding_fingerprint()
                and all(path.exists() for path in required)
                and hashlib.sha256((directory / "source.pdf").read_bytes()).hexdigest() == document_id
                and index_artifacts_valid(directory, existing)
            ):
                return existing, True
        except Exception:
            pass

    directory.mkdir(parents=True, exist_ok=True)
    source_path = directory / "source.pdf"
    _atomic_write_bytes(source_path, data)
    metadata: dict[str, Any] = {
        "document_id": document_id,
        "filename": clean_name,
        "sha256": document_id,
        "page_count": info["page_count"],
        "created_at": utc_now_iso(),
        "parser_version": PARSER_VERSION,
        "ingestion_fingerprint": ingestion_fingerprint,
        "pymupdf4llm_version": _package_version("pymupdf4llm"),
        "embedding_model": EMBEDDING_MODEL,
        "chunk_count": 0,
        "parse_status": "processing",
        "parse_warnings": [],
    }
    write_json(metadata_path, metadata)
    ingestion_started = time.perf_counter()
    try:
        parse_started = time.perf_counter()
        pages, parsed_markdown = parse_pdf(
            source_path, info["page_count"], ocr_tessdata=SCAN_OCR_TESSDATA, ocr_language=SCAN_OCR_LANGUAGE
        )
        metadata["parse_seconds"] = round(time.perf_counter() - parse_started, 3)
        if SCAN_OCR_TESSDATA:
            metadata["ocr_pages"] = [page["page_number"] for page in pages if page.get("text_source") == "ocr"]
            metadata["ocr_failed_pages"] = [page["page_number"] for page in pages if page.get("ocr_failed")]
        chunk_started = time.perf_counter()
        chunks = create_chunks(pages)
        metadata["chunking_seconds"] = round(time.perf_counter() - chunk_started, 3)
        if not chunks:
            if metadata.get("ocr_failed_pages"):
                raise RuntimeError("OCR chưa đọc được PDF scan. Kiểm tra thư mục tessdata và gói ngôn ngữ rồi tải lại.")
            raise RuntimeError(
                "Không trích xuất được văn bản. Nếu đây là PDF scan, cấu hình DEEPRESEARCH_SCAN_OCR_TESSDATA rồi tải lại."
            )

        write_json(directory / "pages.json", pages)
        write_text(directory / "parsed.md", parsed_markdown)
        write_json(directory / "chunks.json", chunks)

        embedding_started = time.perf_counter()
        vectors = embed_passages([chunk["content"] for chunk in chunks])
        if (vectors.dtype != np.float32 or vectors.ndim != 2
                or vectors.shape[0] != len(chunks) or vectors.shape[1] == 0
                or not np.isfinite(vectors).all()
                or not np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-3)):
            raise RuntimeError("Encoder produced invalid or misaligned vectors.")
        metadata["embedding_seconds"] = round(time.perf_counter() - embedding_started, 3)
        _atomic_save_npy(directory / "embeddings.npy", vectors)

        warnings = [
            {"page_number": page["page_number"], "message": warning}
            for page in pages
            for warning in page.get("parser_warning", [])
        ]
        metadata.update(
            {
                "parse_status": "warning" if warnings else "ok",
                "parse_warnings": warnings,
                "chunk_count": len(chunks),
                "embedding_dimensions": int(vectors.shape[1]),
                "embedding_fingerprint": embedding_fingerprint(),
                "total_ingestion_seconds": round(time.perf_counter() - ingestion_started, 3),
                "resource_metrics_after_indexing": capture_resource_metrics(),
            }
        )
        write_json(metadata_path, metadata)
        return metadata, False
    except Exception as exc:
        metadata.update(
            {
                "parse_status": "error",
                "parse_error": str(exc),
            }
        )
        write_json(metadata_path, metadata)
        raise IngestionError(str(exc), document_id=document_id) from exc


def _ingestion_fingerprint() -> str:
    payload = {"parser": PARSER_VERSION,
               "pymupdf4llm": _package_version("pymupdf4llm"),
               "pymupdf": _package_version("pymupdf"),
               "chunk_target": CHUNK_TARGET_WORDS, "chunk_max": CHUNK_MAX_WORDS,
               "chunk_overlap": CHUNK_OVERLAP_WORDS}
    if SCAN_OCR_TESSDATA:
        from src.scan_ocr import ocr_fingerprint

        payload["scan_ocr"] = ocr_fingerprint(SCAN_OCR_TESSDATA, SCAN_OCR_LANGUAGE)
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def index_artifacts_valid(directory: Path, metadata: dict[str, Any]) -> bool:
    try:
        chunks = read_json(directory / "chunks.json")
        pages = read_json(directory / "pages.json")
        vectors = np.load(directory / "embeddings.npy", allow_pickle=False)
        return (
            isinstance(chunks, list) and bool(chunks)
            and isinstance(pages, list) and len(pages) == metadata.get("page_count")
            and sorted(p["page_number"] for p in pages) == list(range(1, len(pages) + 1))
            and len(chunks) == metadata.get("chunk_count")
            and len({c["chunk_id"] for c in chunks}) == len(chunks)
            and all(1 <= c["page_start"] <= c["page_end"] <= len(pages) for c in chunks)
            and vectors.dtype == np.float32 and vectors.ndim == 2
            and vectors.shape == (len(chunks), metadata.get("embedding_dimensions"))
            and vectors.shape[1] > 0 and np.isfinite(vectors).all()
            and np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-3)
        )
    except (OSError, ValueError, TypeError, KeyError, EOFError):
        return False


def _safe_filename(filename: str) -> str:
    name = Path(filename.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f]", "", name).strip()
    return name or "uploaded.pdf"


def _package_version(package: str) -> str:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def _atomic_save_npy(path: Path, array: np.ndarray) -> None:
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".npy.tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            np.save(stream, array, allow_pickle=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise
