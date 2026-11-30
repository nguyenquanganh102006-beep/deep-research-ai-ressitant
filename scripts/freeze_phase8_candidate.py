"""Bind the Phase 8 candidate, code, protocol and reserved holdout before packet creation."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))
from src.benchmark.local_common import file_hash, pipeline_code_hashes, read_json


def current_benchmark_code() -> dict[str, str]:
    return {path.relative_to(ROOT).as_posix(): file_hash(path) for path in
            sorted((ROOT / "src/benchmark").glob("*.py"))}


def freeze(candidate_path: Path, protocol_path: Path, holdout_path: Path,
           output_path: Path) -> dict:
    candidate_path, protocol_path, holdout_path, output_path = (
        path.resolve() for path in (candidate_path, protocol_path, holdout_path, output_path)
    )
    candidate, protocol, holdout = read_json(candidate_path), read_json(protocol_path), read_json(holdout_path)
    if candidate.get("status") != "selected_before_test" or candidate.get("split") != "test":
        raise ValueError("Candidate must be selected and protocol split must be test before freeze")
    if protocol.get("split") != "test" or candidate.get("protocol_path") != protocol_path.relative_to(ROOT).as_posix():
        raise ValueError("Protocol path/split differs from the selected candidate config")
    if file_hash(protocol_path) != candidate.get("protocol_sha256"):
        raise ValueError("Protocol hash differs from candidate config")
    if file_hash(holdout_path) != candidate.get("holdout_manifest_sha256"):
        raise ValueError("Holdout question manifest differs from candidate config")
    if (holdout.get("source_file") != candidate.get("source_question_file")
            or holdout.get("source_file_sha256") != candidate.get("source_question_file_sha256")
            or holdout.get("question_count") != candidate.get("expected_test_question_count")
            or candidate.get("expected_test_question_count") != len(holdout.get("question_ids", []))):
        raise ValueError("Holdout question source/count differs from candidate config")
    if file_hash(ROOT / holdout["source_file"]) != holdout["source_file_sha256"]:
        raise ValueError("Source QA file hash changed before freeze")
    if file_hash(ROOT / candidate["prompt_path"]) != candidate.get("prompt_sha256"):
        raise ValueError("Prompt hash differs from candidate config")
    judge_path = ROOT / candidate["judge_protocol_path"]
    if file_hash(judge_path) != candidate.get("judge_protocol_sha256"):
        raise ValueError("Judge protocol hash differs from candidate config")
    if candidate.get("benchmark_code_sha256") != current_benchmark_code():
        raise ValueError("Benchmark code hashes must be refreshed before freeze")
    if candidate.get("pipeline_code_sha256") != pipeline_code_hashes():
        raise ValueError("Pipeline code hashes must be refreshed before freeze")
    support_hashes = {rel: file_hash(ROOT / rel) for rel in candidate.get("phase6_code_sha256", {})}
    if not support_hashes or support_hashes != candidate.get("phase6_code_sha256"):
        raise ValueError("Pretest support code hashes must be complete and current")
    models = candidate.get("models")
    if (not isinstance(models, list) or len(models) != 2
            or {model.get("role") for model in models} != {"candidate", "baseline"}
            or any(not model.get("model_digest") or not model.get("quantization") for model in models)):
        raise ValueError("Freeze must pin one candidate and one baseline model digest")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    freeze_manifest = {
        "schema_version": "phase8_heldout_freeze_v1",
        "status": "frozen_before_test",
        "freeze_created_at": datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds"),
        "candidate_commit_sha": head,
        "candidate_config_path": candidate_path.relative_to(ROOT).as_posix(),
        "candidate_config_sha256": file_hash(candidate_path),
        "holdout_manifest_path": holdout_path.relative_to(ROOT).as_posix(),
        "holdout_manifest_sha256": file_hash(holdout_path),
        "source_question_file": holdout["source_file"],
        "source_split": holdout["source_split"],
        "test_frozen_sha256": holdout["source_file_sha256"],
        "expected_test_question_count": holdout["question_count"],
        "question_ids": holdout["question_ids"],
        "category_counts": holdout["category_counts"],
        "track": candidate["track"],
        "protocol_path": candidate["protocol_path"],
        "protocol_sha256": candidate["protocol_sha256"],
        "prompt_sha256": candidate["prompt_sha256"],
        "judge_protocol_path": candidate["judge_protocol_path"],
        "judge_protocol_sha256": candidate["judge_protocol_sha256"],
        "models": models,
        "thresholds": candidate["thresholds"],
        "retrieval": candidate["retrieval"],
        "benchmark_code_sha256": candidate["benchmark_code_sha256"],
        "pipeline_code_sha256": candidate["pipeline_code_sha256"],
        "phase6_code_sha256": candidate["phase6_code_sha256"],
        "holdout_provenance": holdout.get("label_provenance"),
        "limitations": holdout.get("limitations", []),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(freeze_manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with output_path.open("xb") as stream:
        stream.write(payload)
    return {"freeze_manifest": str(output_path), "freeze_sha256": hashlib.sha256(payload).hexdigest(),
            "candidate_commit_sha": head, "questions": holdout["question_count"],
            "source_question_sha256": holdout["source_file_sha256"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path,
                        default=ROOT / "configs/benchmark/phase8_heldout_candidate_v1.json")
    parser.add_argument("--protocol", type=Path,
                        default=ROOT / "configs/benchmark/phase8_heldout_protocol_v1.json")
    parser.add_argument("--holdout-manifest", type=Path,
                        default=ROOT / "data/benchmark/phase8_heldout_question_manifest_v1.json")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "data/benchmark/phase8_heldout_freeze_v1.json")
    args = parser.parse_args()
    print(json.dumps(freeze(args.candidate, args.protocol, args.holdout_manifest, args.output),
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
