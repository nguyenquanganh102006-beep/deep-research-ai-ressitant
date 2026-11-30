"""Reserve the never-inferred train split as a new one-use evaluation holdout."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/benchmark"
TRAIN = DATA / "curated_v1/train.jsonl"
DEV = DATA / "curated_v1/dev.jsonl"
OLD_TEST = DATA / "curated_v1/test_frozen.jsonl"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def prediction_overlap(question_ids: set[str]) -> tuple[int, list[str]]:
    record_count = 0
    hits: list[str] = []
    run_root = DATA / "local_llm_runs"
    for path in run_root.rglob("*prediction*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            question_id = row.get("question_id")
            if not question_id:
                continue
            record_count += 1
            if question_id in question_ids:
                hits.append(f"{path.relative_to(ROOT).as_posix()}:{question_id}")
    return record_count, hits


def build(output: Path) -> dict:
    train, dev, old_test = rows(TRAIN), rows(DEV), rows(OLD_TEST)
    qids = [row.get("question_id") for row in train]
    if not train or any(not isinstance(qid, str) or not qid for qid in qids):
        raise ValueError("Train split is empty or has a question without an ID")
    if len(set(qids)) != len(qids):
        raise ValueError("Train split contains duplicate question IDs")
    if any(row.get("split") != "train" for row in train):
        raise ValueError("Source file contains a non-train row")
    if any(not row.get("question") or not row.get("paper_ids") or not row.get("category")
           or not row.get("reference_answer") or not row.get("expected_reasoning_checks")
           for row in train):
        raise ValueError("Train split contains an incomplete QA record")
    train_papers = {paper for row in train for paper in row["paper_ids"]}
    dev_papers = {paper for row in dev for paper in row.get("paper_ids", [])}
    old_test_papers = {paper for row in old_test for paper in row.get("paper_ids", [])}
    if train_papers & (dev_papers | old_test_papers):
        raise ValueError("Train paper groups overlap dev or the Phase 6 frozen test")
    train_ids = set(qids)
    records_scanned, hits = prediction_overlap(train_ids)
    if hits:
        raise ValueError(f"Train IDs already appear in prediction history: {hits[:5]}")

    manifest = {
        "schema_version": "phase8_heldout_question_manifest_v1",
        "created_at": datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds"),
        "evaluation_role": "one_use_heldout_after_phase7_candidate_selection",
        "source_file": TRAIN.relative_to(ROOT).as_posix(),
        "source_split": "train",
        "source_file_sha256": sha256(TRAIN),
        "question_count": len(train),
        "question_ids": qids,
        "category_counts": dict(sorted(Counter(row["category"] for row in train).items())),
        "paper_ids": sorted(train_papers),
        "paper_group_overlap_with_dev": 0,
        "paper_group_overlap_with_phase6_test": 0,
        "prediction_history_records_scanned": records_scanned,
        "prediction_history_question_id_hits": 0,
        "label_provenance": "AI-curated and AI-reviewed; not human/expert gold",
        "limitations": [
            "The original train split is reassigned for one-use evaluation; its source file remains unchanged.",
            "Only 112 cases are available and category counts are imbalanced; category-level confidence is limited.",
            "No question ID from this split has a recorded model prediction in local benchmark run history.",
        ],
    }
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with output.open("xb") as stream:
        stream.write(payload)
    return {"output": str(output), "questions": len(train),
            "source_file_sha256": manifest["source_file_sha256"],
            "manifest_sha256": hashlib.sha256(payload).hexdigest(),
            "category_counts": manifest["category_counts"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=DATA / "phase8_heldout_question_manifest_v1.json")
    args = parser.parse_args()
    print(json.dumps(build(args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
