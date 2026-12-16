"""Run the app's PDF ingestion and retrieval on a label-free fixture."""
import argparse
import json
import time
from threading import Event, Thread
import os
import re
import subprocess

import psutil
from pathlib import Path

from scripts.prepare_qwen_optimization import digest, rows
from scripts.qwen_table_evidence import format_table_evidence
from src.ingest import ingest_pdf_bytes
from src.retriever import retrieve



def guarded_answer(model, answer, record):
    finished = Event()
    floor_hit = Event()
    minimum = psutil.virtual_memory().available
    if minimum < 2**30:
        record.update(minimum_available_ram_bytes=minimum, ram_floor_hit=True)
        subprocess.run(["ollama", "stop", model], check=False, timeout=15)
        raise RuntimeError("RAM floor reached before generation")

    def monitor():
        nonlocal minimum
        while not finished.is_set():
            minimum = min(minimum, psutil.virtual_memory().available)
            if minimum < 2**30:
                floor_hit.set()
                subprocess.run(["ollama", "stop", model], check=False, timeout=15)
                return
            finished.wait(1)

    worker = Thread(target=monitor, daemon=True)
    worker.start()
    try:
        result = answer()
    finally:
        finished.set()
        worker.join()
        record["minimum_available_ram_bytes"] = minimum
        record["ram_floor_hit"] = floor_hit.is_set()
    if floor_hit.is_set():
        raise RuntimeError("RAM floor reached during generation")
    return result


def _write_checkpoint_row(stream, record):
    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    stream.flush()
    os.fsync(stream.fileno())


def run(fixtures, output, *, generate=False, resume=False, seed=45, prompt_file=None, prefer_structured_images=False, prefer_numbered_elements=False, format_tables=False, full_page_images=False):
    from config import NUM_CTX, NUM_PREDICT, RETRIEVAL_TOP_K, TEMPERATURE
    from src.llm import answer_question, needs_visual_evidence, ollama_client
    from src.parser import prioritize_visual_evidence, render_evidence_pages, render_page_png

    model = "qwen3.5:4b"
    extra_prompt = prompt_file.read_text(encoding="utf-8-sig").strip() if prompt_file else None
    cases = rows(fixtures)
    ids = set()
    for case in cases:
        if set(case) != {"id", "question", "pdf_path"} or case["id"] in ids:
            raise ValueError("Expected unique, label-free cases")
        ids.add(case["id"])

    done = set()
    if generate:
        client = ollama_client()
        info = next(item for item in client.list().models if item.model == model)
        if info.details.quantization_level.upper() != "Q4_K_M":
            raise ValueError("Expected Q4_K_M")
        manifest = {
            "fixture": digest(fixtures), "seed": seed, "model_digest": info.digest,
            "settings": [NUM_CTX, NUM_PREDICT, RETRIEVAL_TOP_K, TEMPERATURE],
            "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "code": {str(path): digest(path) for path in
                     [Path("config.py"), Path(__file__), *sorted(Path("src").rglob("*.py"))]},
            "pdfs": {path: digest(Path(path)) for path in sorted({case["pdf_path"] for case in cases})},
        }
        if prefer_structured_images:
            manifest["prefer_structured_images"] = True
        if prefer_numbered_elements:
            manifest["prefer_numbered_elements"] = True
        if full_page_images:
            manifest["full_page_images"] = True
        if format_tables:
            manifest["format_tables_sha256"] = digest(Path("scripts/qwen_table_evidence.py"))
        if prompt_file:
            manifest["extra_prompt_sha256"] = digest(prompt_file)
        manifest_path = output.with_suffix(".manifest.json")
        if resume:
            if json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
                raise ValueError("Run manifest changed")
            previous = rows(output) if output.exists() else []
            done = {row["id"] for row in previous}
            if len(done) != len(previous) or not done <= ids:
                raise ValueError("Invalid prediction checkpoint")
        if done == ids:
            return
        for _ in range(60):
            if psutil.virtual_memory().available < 6 * 2**30:
                raise SystemExit("Preflight requires 6 GiB RAM available for 60 seconds")
            if client.ps().models:
                raise SystemExit("Preflight requires Ollama to have no loaded models")
            time.sleep(1)
        if not resume:
            with manifest_path.open("x", encoding="utf-8") as stream:
                json.dump(manifest, stream, indent=2)

    with output.open("a" if resume else "x", encoding="utf-8") as stream:
        documents = {}
        for case in cases:
            if case["id"] in done:
                continue
            if generate and psutil.virtual_memory().available < 2**30:
                subprocess.run(["ollama", "stop", model], check=False)
                raise SystemExit("Paused at the 1 GiB RAM floor")
            path = Path(case["pdf_path"])
            record = {"id": case["id"]}
            try:
                if path not in documents:
                    start = time.perf_counter()
                    metadata, cached = ingest_pdf_bytes(path.read_bytes(), path.name)
                    record.update(ingest_seconds=time.perf_counter() - start, cache_hit=cached)
                    documents[path] = metadata["document_id"]

                start = time.perf_counter()
                matches = retrieve(documents[path], case["question"],
                                   prefer_numbered_elements=prefer_numbered_elements)
                record.update(retrieval_seconds=time.perf_counter() - start,
                              matches=[{key: hit[key] for key in ("chunk_id", "page_start", "page_end")}
                                       for hit in matches])
                if generate:
                    question = case["question"]
                    image_matches = (prioritize_visual_evidence(question, matches)
                                     if prefer_structured_images else matches)
                    table_image = prefer_structured_images and bool(
                        re.search(r"\b(?:table|b?ng)\b", question, re.IGNORECASE)
                    )
                    images = (render_evidence_pages(path, image_matches, question=question)
                              if table_image or needs_visual_evidence(question, matches) else None)
                    if full_page_images and images:
                        images = [(page, render_page_png(path, page)) for page, _ in images]
                    answer_matches = format_table_evidence(question, matches) if format_tables else matches
                    if format_tables:
                        record["formatted_table_chunks"] = [
                            old["chunk_id"] for old, new in zip(matches, answer_matches)
                            if old["content"] != new["content"]
                        ]
                    record.update(guarded_answer(
                        model,
                        lambda: answer_question(question, answer_matches, images,
                                                model_name=model, seed=seed,
                                                extra_system_prompt=extra_prompt),
                        record,
                    ))
                record["pipeline_seconds"] = time.perf_counter() - start
                record["status"] = "completed"
            except Exception as exc:
                record.update(status="error", error=f"{type(exc).__name__}: {exc}")
            if record.get("ram_floor_hit"):
                # A RAM interruption is an attempt, not a finalized prediction.
                # Keep checkpoints unique so resume picks up this case again.
                ram_errors = output.with_suffix(".ram-errors.jsonl")
                with ram_errors.open("a", encoding="utf-8") as attempts:
                    _write_checkpoint_row(attempts, record)
                print(record["id"], "paused at RAM floor", flush=True)
                raise SystemExit("Paused at the 1 GiB RAM floor")
            _write_checkpoint_row(stream, record)
            print(record["id"], record["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seed", type=int, default=45)
    parser.add_argument("--prompt-file", type=Path)
    parser.add_argument("--prefer-structured-images", action="store_true")
    parser.add_argument("--prefer-numbered-elements", action="store_true")
    parser.add_argument("--format-tables", action="store_true")
    parser.add_argument("--full-page-images", action="store_true")
    args = parser.parse_args()
    if args.resume and not args.generate:
        parser.error("--resume requires --generate")
    run(args.fixtures, args.out, generate=args.generate, resume=args.resume, seed=args.seed,
        prompt_file=args.prompt_file, prefer_structured_images=args.prefer_structured_images,
        prefer_numbered_elements=args.prefer_numbered_elements, format_tables=args.format_tables,
        full_page_images=args.full_page_images)
