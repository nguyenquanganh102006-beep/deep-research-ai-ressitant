"""Verify the frozen corpus and prepare label-free Qwen optimization fixtures."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import pymupdf

ROOT = Path("data/benchmark")
DATA = ROOT / "curated_v1"


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(block)
        return checksum.hexdigest()


def prepare():
    manifest = json.loads((ROOT / "dataset_manifest.json").read_text(encoding="utf-8"))
    checksums = next(
        value for value in manifest.values()
        if isinstance(value, dict) and "curated_v1/dev.jsonl" in value
    )
    for name in ("papers", "dev", "train", "test_frozen"):
        path = DATA / f"{name}.jsonl"
        if digest(path) != checksums[path.relative_to(ROOT).as_posix()]["sha256"]:
            raise ValueError(f"Frozen checksum mismatch: {path}")

    papers = {}
    for paper in rows(DATA / "papers.jsonl"):
        path = Path(paper["pdf_path"])
        if not path.is_file():
            path = DATA / "papers" / path.name
        if digest(path) != paper["pdf_sha256"]:
            raise ValueError(f"PDF checksum mismatch: {path}")
        with pymupdf.open(path) as pdf:
            if pdf.page_count != paper["page_count"]:
                raise ValueError(f"PDF page count mismatch: {path}")
        papers[paper["paper_id"]] = path

    seen = set()
    fixtures = {}
    for name, expected in (("dev", 120), ("train", 112), ("test_frozen", 268)):
        split = sorted(rows(DATA / f"{name}.jsonl"), key=lambda row: row["question_id"])
        if len(split) != expected:
            raise ValueError(f"Unexpected size: {name}")
        for row in split:
            key = row["question_id"]
            if key in seen or len(row["paper_ids"]) != 1:
                raise ValueError(f"Duplicate question or invalid paper link: {key}")
            papers[row["paper_ids"][0]]
            seen.add(key)

        limits = {("math", "vi"): 1, ("math", "en"): 1, ("code", "vi"): 2,
                  ("table", "vi"): 2, ("unanswerable", "vi"): 2}
        counts = Counter()
        cases = []
        smoke = []
        for row in split:
            case = dict(id=row["question_id"], question=row["question"],
                        pdf_path=papers[row["paper_ids"][0]].as_posix())
            cases.append(case)
            group = row["category"], row["language"]
            if counts[group] < limits.get(group, 0):
                smoke.append(case)
                counts[group] += 1
        fixtures[name] = cases
        if name == "dev":
            if counts != limits:
                raise ValueError("Incomplete smoke sample")
            fixtures["smoke"] = smoke
    print(f"Verified {len(papers)} PDFs and {len(seen)} questions")
    return fixtures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    fixtures = prepare()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, cases in fixtures.items():
            with (args.out / f"{name}.jsonl").open("x", encoding="utf-8") as stream:
                for case in cases:
                    stream.write(json.dumps(case, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
