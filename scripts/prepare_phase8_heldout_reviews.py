"""Create blind AI review inputs for a completed Phase 8 heldout run."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.prepare_repeat_blind_reviews import prepare as prepare_blind
from src.benchmark.local_common import file_hash, read_json, read_rows
from src.benchmark.scoring_local import review_id


def _write_or_verify(path: Path, rows: list[dict]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = b"".join((json.dumps(row, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":")) + "\n").encode("utf-8") for row in rows)
    if path.exists():
        if path.read_bytes() != payload:
            raise FileExistsError(f"Refusing to overwrite review input: {path}")
    else:
        with path.open("xb") as stream:
            stream.write(payload)
    return hashlib.sha256(payload).hexdigest()


def prepare(run_dir: Path, packet_path: Path, freeze_path: Path,
            labels_path: Path, seed: int = 20261130) -> dict:
    run_dir, packet_path, freeze_path, labels_path = (
        path.resolve() for path in (run_dir, packet_path, freeze_path, labels_path)
    )
    freeze = read_json(freeze_path)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if freeze.get("candidate_commit_sha") != head or freeze.get("status") != "frozen_before_test":
        raise ValueError("Current commit does not match the pretest freeze")
    if (file_hash(labels_path) != freeze.get("test_frozen_sha256")
            or labels_path.relative_to(ROOT).as_posix() != freeze.get("source_question_file")):
        raise ValueError("Heldout QA file differs from the pretest freeze")
    run_manifest = read_json(run_dir / "manifest.json")
    packet_manifest = read_json(packet_path.with_suffix(".manifest.json"))
    if (run_manifest.get("git_sha") != head
            or run_manifest.get("freeze_manifest_sha256") != file_hash(freeze_path)
            or run_manifest.get("test_frozen_sha256") != freeze.get("test_frozen_sha256")
            or run_manifest.get("packets_sha256") != file_hash(packet_path)
            or packet_manifest.get("freeze_manifest_sha256") != file_hash(freeze_path)
            or packet_manifest.get("test_frozen_sha256") != freeze.get("test_frozen_sha256")
            or packet_manifest.get("label_fields_excluded") is not True):
        raise ValueError("Run or packet manifest does not match the frozen holdout")
    labels = {row["question_id"]: row for row in read_rows(labels_path)}
    if list(labels) != freeze.get("question_ids"):
        raise ValueError("Heldout label IDs/count differ from the freeze")
    packets = read_rows(packet_path)
    packet_by_qid = {packet["question_id"]: packet for packet in packets}
    if set(packet_by_qid) != set(labels) or len(packets) != freeze.get("expected_test_question_count"):
        raise ValueError("Packet IDs differ from the frozen heldout questions")
    predictions = read_rows(run_dir / "predictions.jsonl")
    latest: dict[tuple[str, str], dict] = {}
    for prediction in predictions:
        latest[(prediction["model_digest"], prediction["question_id"])] = prediction
    templates, pending = [], []
    for prediction in latest.values():
        if prediction.get("status") != "completed":
            continue
        qid = prediction["question_id"]
        label, packet = labels.get(qid), packet_by_qid.get(qid)
        if label is None or packet is None:
            raise ValueError(f"Prediction is outside the frozen packets: {qid}")
        if (prediction.get("packet_sha256") != packet.get("packet_sha256")
                or prediction.get("evidence_sha256") != packet.get("evidence_sha256")
                or not prediction.get("input_sha256")
                or prediction.get("question") != packet.get("question")
                or prediction.get("category") != label.get("category")
                or prediction.get("question") != label.get("question")):
            raise ValueError(f"Prediction input/question identity mismatch: {qid}")
        rid = review_id(prediction)
        templates.append({
            "review_id": rid, "question_id": qid, "category": label["category"],
            "question": label["question"], "answer": prediction.get("answer", ""),
            "reference_answer": label["reference_answer"],
            "rubric": label["expected_reasoning_checks"],
            "correctness": None, "citation_supported": None, "primary_error": None,
            "reviewer": None, "provenance": None,
            "note": "Evaluator-only blind heldout review; never send to a tested model.",
        })
        pending.append({"review_id": rid, "question_id": qid,
                        "category": label["category"], "answer": prediction.get("answer", "")})

    template_path = run_dir / "review_template.jsonl"
    pending_path = run_dir / "judging/phase8_pending_reviews_v1.jsonl"
    _write_or_verify(template_path, templates)
    pending_sha = _write_or_verify(pending_path, pending)
    blind_manifest = prepare_blind(
        run_dir, packet_path, pending_path, run_dir / "judging/phase8_blind_packets_v1", seed
    )
    return {"completed_review_inputs": len(templates), "pending_sha256": pending_sha,
            "template_sha256": file_hash(template_path),
            "blind_review_count": blind_manifest["blind_review_count"],
            "blind_manifest": str(run_dir / "judging/phase8_blind_packets_v1/blind_review_manifest_v1.json")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--packets", type=Path, required=True)
    parser.add_argument("--freeze-manifest", type=Path,
                        default=ROOT / "data/benchmark/phase8_heldout_freeze_v1.json")
    parser.add_argument("--labels-file", type=Path,
                        default=ROOT / "data/benchmark/curated_v1/train.jsonl")
    parser.add_argument("--random-seed", type=int, default=20261130)
    args = parser.parse_args()
    print(json.dumps(prepare(args.run_dir, args.packets, args.freeze_manifest,
                             args.labels_file, args.random_seed), ensure_ascii=False))


if __name__ == "__main__":
    main()
