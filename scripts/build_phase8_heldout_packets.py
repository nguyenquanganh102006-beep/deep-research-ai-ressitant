"""Build label-free Track B packets from the Phase 8 pre-frozen holdout."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config import PROJECT_ROOT
from src.benchmark.evidence_packets import save_packets
from src.benchmark.local_common import (CONFIG, DATA, file_hash, fingerprint,
                                        pipeline_code_hashes, read_json, read_rows)
from src.benchmark.runner_local import messages_for


def _benchmark_code_hashes() -> dict[str, str]:
    return {path.relative_to(ROOT).as_posix(): file_hash(path) for path in
            sorted((ROOT / "src/benchmark").glob("*.py"))}


def _validate_freeze(freeze_path: Path) -> tuple[dict, dict, dict, list[dict]]:
    freeze = read_json(freeze_path)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if freeze.get("status") != "frozen_before_test" or freeze.get("candidate_commit_sha") != head:
        raise ValueError("Current commit differs from the pretest freeze")
    candidate_path = ROOT / freeze["candidate_config_path"]
    candidate = read_json(candidate_path)
    protocol_path = ROOT / freeze["protocol_path"]
    protocol = read_json(protocol_path)
    holdout_path = ROOT / freeze["holdout_manifest_path"]
    holdout = read_json(holdout_path)
    if (file_hash(candidate_path) != freeze.get("candidate_config_sha256")
            or file_hash(holdout_path) != freeze.get("holdout_manifest_sha256")
            or file_hash(protocol_path) != freeze.get("protocol_sha256")
            or candidate.get("models") != freeze.get("models")
            or candidate.get("thresholds") != freeze.get("thresholds")
            or candidate.get("retrieval") != freeze.get("retrieval")
            or candidate.get("phase6_code_sha256") != freeze.get("phase6_code_sha256")
            or candidate.get("protocol_sha256") != freeze.get("protocol_sha256")):
        raise ValueError("Candidate config, protocol or holdout manifest differs from the freeze")
    if protocol.get("split") != "test" or protocol.get("seed") != candidate.get("seed"):
        raise ValueError("Test protocol split/seed differs from preregistered candidate config")
    if file_hash(ROOT / candidate["prompt_path"]) != freeze.get("prompt_sha256"):
        raise ValueError("Prompt hash differs from the freeze")
    if file_hash(ROOT / freeze["judge_protocol_path"]) != freeze.get("judge_protocol_sha256"):
        raise ValueError("Judge protocol hash differs from the freeze")
    if _benchmark_code_hashes() != freeze.get("benchmark_code_sha256"):
        raise ValueError("Benchmark source code differs from the freeze")
    if pipeline_code_hashes() != freeze.get("pipeline_code_sha256"):
        raise ValueError("PDF ingestion/retrieval source code differs from the freeze")
    support = {rel: file_hash(ROOT / rel) for rel in freeze.get("phase6_code_sha256", {})}
    if not support or support != freeze.get("phase6_code_sha256"):
        raise ValueError("Pretest support scripts differ from the freeze")
    source = ROOT / freeze["source_question_file"]
    if file_hash(source) != freeze.get("test_frozen_sha256"):
        raise ValueError("Source QA split changed after freeze")
    if (holdout.get("source_file") != freeze.get("source_question_file")
            or holdout.get("source_file_sha256") != freeze.get("test_frozen_sha256")
            or holdout.get("question_ids") != freeze.get("question_ids")):
        raise ValueError("Frozen question manifest differs from the source split")
    rows = read_rows(source)
    ids = [row.get("question_id") for row in rows]
    if (len(rows) != freeze.get("expected_test_question_count")
            or ids != freeze.get("question_ids") or len(set(ids)) != len(ids)):
        raise ValueError("Source question IDs/count differ from the freeze")
    return freeze, candidate, protocol, rows


def build(freeze_path: Path, output_path: Path) -> dict:
    freeze_path, output_path = freeze_path.resolve(), output_path.resolve()
    freeze, candidate, protocol, questions = _validate_freeze(freeze_path)
    if output_path.exists() or output_path.with_suffix(".manifest.json").exists():
        raise FileExistsError(f"Refusing to overwrite frozen packets: {output_path}")
    paper_path = DATA / "curated_v1/papers.jsonl"
    papers = {row["paper_id"]: row for row in read_rows(paper_path)}
    max_pages = int(candidate["retrieval"]["max_source_pages"])
    if max_pages < 1:
        raise ValueError("Frozen source page limit must be positive")
    from src.ingest import ingest_pdf_bytes
    from src.retriever import retrieve

    prompt = (CONFIG / "prompt_v1.txt").read_text(encoding="utf-8")
    parsed: dict[str, dict] = {}
    packets: list[dict] = []
    for question in questions:
        if question.get("split") != "train":
            raise ValueError("Only the reserved original train split may supply this holdout")
        evidence: list[dict] = []
        for paper_id in question["paper_ids"]:
            paper = papers.get(paper_id)
            if paper is None:
                raise ValueError(f"Unknown frozen paper: {paper_id}")
            source = PROJECT_ROOT / paper["pdf_path"]
            if paper_id not in parsed:
                if file_hash(source) != paper["pdf_sha256"]:
                    raise ValueError(f"Frozen PDF checksum mismatch: {paper_id}")
                parsed[paper_id], _ = ingest_pdf_bytes(
                    source.read_bytes(), source.name, max_pages=max_pages
                )
            for chunk in retrieve(parsed[paper_id]["document_id"], question["question"],
                                  top_k=int(protocol["retrieval_top_k"]),
                                  max_contexts=int(protocol["retrieval_top_k"]),
                                  include_neighbors=False):
                evidence.append({
                    "paper_id": paper_id, "pdf_sha256": paper["pdf_sha256"],
                    "chunk_id": chunk["chunk_id"], "page_start": chunk["page_start"],
                    "page_end": chunk["page_end"], "content": chunk["content"],
                    "dense_score": chunk["dense_score"], "bm25_score": chunk["bm25_score"],
                    "rrf_score": chunk["rrf_score"],
                })
        packet = {
            "schema_version": 1, "track": "retrieved_text_frozen", "split": "test",
            "question_id": question["question_id"], "question": question["question"],
            "paper_ids": question["paper_ids"], "category": question["category"],
            "evidence": evidence, "images": [],
            "retrieval_provenance": {
                paper_id: {key: parsed[paper_id].get(key) for key in
                           ("document_id", "parser_version", "ingestion_fingerprint",
                            "embedding_model", "embedding_fingerprint", "embedding_dimensions")}
                for paper_id in question["paper_ids"]
            },
            "source_evidence_sha256": fingerprint({"evidence": evidence, "images": []}),
            "gold_evidence_status": "not_applicable", "verification_receipt": None,
        }
        packet["evidence_sha256"] = fingerprint({"evidence": evidence, "images": []})
        packet["packet_sha256"] = fingerprint(packet)
        if {"reference_answer", "expected_reasoning_checks", "answer", "rubric"} & set(packet):
            raise ValueError("QA labels leaked into a model packet")
        messages_for(packet, prompt, protocol)
        packets.append(packet)

    result = save_packets(packets, output_path)
    manifest_path = output_path.with_suffix(".manifest.json")
    packet_manifest = read_json(manifest_path)
    expected_ids = freeze["question_ids"]
    if packet_manifest.get("question_ids") != expected_ids:
        raise ValueError("Built packet IDs do not exactly match the frozen question IDs")
    packet_manifest.update({
        "split": "test", "track": "retrieved_text_frozen",
        "freeze_manifest_sha256": file_hash(freeze_path),
        "candidate_commit_sha": freeze["candidate_commit_sha"],
        "test_frozen_sha256": freeze["test_frozen_sha256"],
        "source_question_file": freeze["source_question_file"],
        "source_split": freeze["source_split"],
        "holdout_manifest_sha256": freeze["holdout_manifest_sha256"],
        "papers_manifest_sha256": file_hash(paper_path),
        "protocol_sha256": freeze["protocol_sha256"],
        "retrieval_top_k": int(protocol["retrieval_top_k"]),
        "label_fields_excluded": True,
    })
    manifest_path.write_text(json.dumps(packet_manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    return {"packets": result["packets"], "sha256": file_hash(output_path),
            "source_question_sha256": freeze["test_frozen_sha256"],
            "manifest": str(manifest_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze-manifest", type=Path,
                        default=DATA / "phase8_heldout_freeze_v1.json")
    parser.add_argument("--output", type=Path,
                        default=DATA / "local_llm_packets/phase8_heldout_retrieved_text_v1.jsonl")
    args = parser.parse_args()
    print(json.dumps(build(args.freeze_manifest, args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
