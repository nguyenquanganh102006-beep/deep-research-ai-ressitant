"""Verify the runtime dataset in a project or a restored backup. Read-only."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing


def verify(path, expected):
    with path.open("rb") as f:
        value = hashlib.file_digest(f, "sha256").hexdigest()
    if value != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")


def check(root):
    root = root.resolve()
    catalog = root / "data/catalog/v1"
    index = root / "data/corpus/index/v1"
    for folder, files in [(catalog, ("catalog.sqlite",)), (index, ("embeddings.npy", "search.sqlite", "quality_report.json", "papers.jsonl"))]:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        for name in files:
            verify(folder / name, manifest["files"][name]["sha256"])
        print(folder.name, manifest["papers"], "records", flush=True)
    with closing(sqlite3.connect((index / "search.sqlite").as_uri()+"?mode=ro", uri=True)) as db:
        if db.execute("SELECT count(*) FROM chunks").fetchone()[0] != manifest["chunks"]:
            raise ValueError("Unexpected chunk count")
        papers = dict(db.execute("SELECT paper_id,metadata_json FROM papers"))
    if len(papers) != manifest["papers"]:
        raise ValueError("Unexpected paper count")
    for key, metadata in papers.items():
        rel = json.loads(metadata)["local_pdf_path"].replace(chr(92), "/")
        path = (root / rel).resolve()
        if not path.is_relative_to(root / "data/corpus/raw"):
            raise ValueError(f"Invalid PDF path: {rel}")
        verify(path, manifest["source_pdf_sha256"][key])
    print(len(papers), "PDFs verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", type=Path, default=Path.cwd())
    check(parser.parse_args().root)
