import datetime
import hashlib
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
for flag in (
    "TABLE_LAYOUT_EVIDENCE",
    "PROCEDURE_EVIDENCE",
    "FORMULA_EVIDENCE",
    "EXACT_CALCULATION",
    "PROSE_EVIDENCE",
):
    os.environ["DEEPRESEARCH_" + flag] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.update(
    DEEPRESEARCH_MODEL="qwen3.5:4b",
    DEEPRESEARCH_NUM_CTX="4096",
    DEEPRESEARCH_NUM_PREDICT="220",
    DEEPRESEARCH_TEMPERATURE="0.15",
    DEEPRESEARCH_TOP_K="4",
    DEEPRESEARCH_MAX_CONTEXTS="6",
    DEEPRESEARCH_SCAN_OCR_TESSDATA="",
)

base = Path("data/benchmark/pipeline_repairs/general_qa")
os.environ.update(
    DEEPRESEARCH_MATH_REVIEW="0",
    DEEPRESEARCH_MAX_PAGES="200",
    DEEPRESEARCH_DATA_DIR=str((base / "isolated_index").resolve()),
)
mode, split = sys.argv[1:]
final = mode == "final"
if final:
    if split != "test_frozen":
        raise ValueError("Use final test_frozen")
    for feature in ("LOOP_TRACE", "SIGNATURE_LABELS", "SCOPE_AUDIT", "TABLE_VISION",
                    "SUPPLEMENT", "ALGORITHM_BOX", "TABLE_BLOCKS"):
        os.environ["DEEPRESEARCH_" + feature] = "1"
    os.environ["DEEPRESEARCH_PROCEDURE_SEARCH"] = "0"
if mode not in ("control", "candidate", "final"):
    raise ValueError(mode)
os.environ["DEEPRESEARCH_GENERAL_QA"] = str(int(mode == "candidate"))
import config
from scripts.run_qwen_optimization import guarded_answer, _write_checkpoint_row
from src.ingest import ingest_pdf_bytes
from src.llm import answer_question, needs_visual_evidence, ollama_client
from src.parser import render_evidence_pages
from src.retriever import retrieve
from src.storage import paper_dir, read_json


if split not in ("dev", "test_frozen", "transfer", "variants", "fresh"):
    raise ValueError(split)
revision="" if final else os.environ.get("GENERAL_QA_REVISION","")
if revision not in ("","v4","v5","v6","v7","v8"):
    raise ValueError(revision)
root = base / ("trial_" + mode + "_" + split + ("_"+revision if revision else ""))
root.mkdir(parents=True, exist_ok=True)
source = Path("data/benchmark/qwen35_4b_optimization/fixtures_v1") / (split + ".jsonl")
if split in ("transfer", "variants", "fresh"):
    source = base / f"{split}_v1/fixtures.jsonl"
predictions = root / "predictions.jsonl"


def rows(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line
    ]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


fixture = rows(source)
assert (
    len(fixture)
    == len({row["id"] for row in fixture})
    == {"dev": 120, "test_frozen": 268, "transfer": 36, "variants": 30, "fresh": 36}[split]
)
assert all(set(row) == {"id", "question", "pdf_path"} for row in fixture)
model = config.MODEL_NAME
info = next(row for row in ollama_client().list().models if row.model == model)
manifest = {
    "fixture": str(source.relative_to(Path.cwd()))
    if source.is_relative_to(Path.cwd())
    else str(source),
    "fixture_sha256": digest(source),
    "model": model,
    "model_digest": info.digest,
    "quantization": info.details.quantization_level,
    "seed": 45,
    "context": config.NUM_CTX,
    "predict": config.NUM_PREDICT,
    "temperature": config.TEMPERATURE,
    "top_k": config.RETRIEVAL_TOP_K,
    "max_contexts": config.RETRIEVAL_MAX_CONTEXTS,
    "flags": {
        flag: getattr(config, flag)
        for flag in (
            "TABLE_LAYOUT_EVIDENCE",
            "PROCEDURE_EVIDENCE",
            "FORMULA_EVIDENCE",
            "EXACT_CALCULATION",
            "PROSE_EVIDENCE",
        )
    },
    "max_pages": config.MAX_PAGES,
    "math_review": False,
    "scan_ocr": bool(config.SCAN_OCR_TESSDATA),
    "ram_floor_bytes": 2**30,
    "mode": mode,
    "loop_trace": os.getenv("DEEPRESEARCH_LOOP_TRACE")=="1",
    "experimental":{name:os.getenv("DEEPRESEARCH_"+name)=="1" for name in ("SIGNATURE_LABELS","SCOPE_AUDIT","TABLE_VISION","SUPPLEMENT","ALGORITHM_BOX","TABLE_BLOCKS","PROCEDURE_SEARCH")},
    "pipeline": "upload backend: ingest, retrieve, render, answer",
    "code": {
        str(p): digest(p)
        for p in [
            Path(__file__),
            Path("app.py"),
            Path("config.py"),
            *sorted(Path("general_qa").glob("*.py")),
            *sorted(Path("src").rglob("*.py")),
        ]
    },
    "pdfs": {
        path: digest(Path(path)) for path in sorted({c["pdf_path"] for c in fixture})
    },
}
if final:
    from src.intent_router import route
    from src.adaptive_qa import gather, synthesize
    manifest["pipeline"] = "single PDF, new thread, UI routing and synthesis or V7 lookup"
    manifest["code"]["scripts/run_qwen_optimization.py"] = digest(Path("scripts/run_qwen_optimization.py"))
if split == "fresh":
    from src.corpus.index import search as corpus_search

    corpus_index = Path(os.getenv("DEEPRESEARCH_CORPUS_INDEX", "data/corpus/index/v1"))
    papers = {r["local_pdf_path"]: r for r in rows(source.with_name("papers.jsonl"))}
    assert {name: r["pdf_sha256"] for name, r in papers.items()} == manifest["pdfs"]
    manifest.update(pipeline="Corpus C: search, render, answer", top_k=5,
                    corpus=digest(corpus_index / "manifest.json"),
                    papers=digest(source.with_name("papers.jsonl")))
manifest_path = root / "manifest.json"
if manifest_path.exists():
    assert read_json(manifest_path) == manifest, "Resume manifest changed"
else:
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
done = {r["id"] for r in rows(predictions)} if predictions.exists() else set()
documents = {}
with predictions.open("a", encoding="utf-8") as output:
    for case in fixture:
        if case["id"] in done:
            continue
        record = {
            "id": case["id"],
            "start": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        path, question = Path(case["pdf_path"]), case["question"]
        started = time.perf_counter()

        def run():
            if split == "fresh":
                pdf = path
                paper_id = papers[case["pdf_path"]]["paper_id"]
                record["paper_id"] = paper_id
                t = time.perf_counter()
                matches = corpus_search(corpus_index, question, paper_id=paper_id)
                if not matches or any(m["paper_id"] != paper_id for m in matches):
                    raise ValueError("Corpus source mismatch")
            else:
                if path not in documents:
                    t = time.perf_counter()
                    meta, cached = ingest_pdf_bytes(path.read_bytes(), path.name)
                    documents[path] = (meta["document_id"], cached)
                    record["ingest_seconds"] = round(time.perf_counter() - t, 3)
                doc, cached = documents[path]
                record["cache_hit"] = cached
                directory = paper_dir(doc)
                pdf = directory / "source.pdf"
                t = time.perf_counter()
                if final:
                    kind, hints = route(question, model)
                    record["intent"] = kind or "lookup"
                    record["routing_seconds"] = round(time.perf_counter() - t, 3)
                    t = time.perf_counter()
                    matches = gather(question, kind, lambda q: retrieve(doc, q), hints=hints)
                else:
                    matches = retrieve(doc, question)
            record["retrieval_seconds"] = round(time.perf_counter() - t, 3)
            record["matches"] = [
                {k: hit[k] for k in ("chunk_id", "page_start", "page_end")}
                for hit in matches
            ]
            t = time.perf_counter()
            if final and kind and any(x.get("content", "").strip() for x in matches):
                record["render_seconds"] = 0
                record.update(synthesize(question, kind, matches, model, hints=hints, pdf=pdf))
                return
            images = (
                render_evidence_pages(pdf, matches, question=question)
                if needs_visual_evidence(question, matches)
                else None
            )
            record["render_seconds"] = round(time.perf_counter() - t, 3)
            result = answer_question(
                question,
                matches,
                images,
                model_name=model,
                seed=45,
                qa_profile="v7" if final else None,
                scan_pdf_path=pdf if final and any(x.get("ocr_regions") for x in matches) else None,
                table_pdf_path=pdf,
                procedure_pdf_path=pdf,
                formula_pdf_path=pdf,
                calculation_pdf_path=pdf,
                scan_table_pages=None if split == "fresh" else read_json(directory / "pages.json"),
            )
            record.update(result)

        try:
            guarded_answer(model, run, record)
            record["status"] = "completed"
        except Exception as exc:
            record.update(status="error", error=f"{type(exc).__name__}: {exc}")
        record["pipeline_seconds"] = round(time.perf_counter() - started, 3)
        if record.get("ram_floor_hit"):
            with (root / "ram-attempts.jsonl").open("a", encoding="utf-8") as error:
                _write_checkpoint_row(error, record)
            print(case["id"], "RAM floor", flush=True)
            raise SystemExit(42)
        _write_checkpoint_row(output, record)
        print(case["id"], record["status"], record["pipeline_seconds"], flush=True)
        if final:
            done.add(case["id"])
            Path("docs/FINAL_PROGRESS.md").write_text(
                f"# Kiểm tra bản cuối trên PDF\n\nĐã ghi {len(done)}/268 lượt. "
                f"Lượt gần nhất {case['id']} · {record['status']}. Chưa chấm nội dung.\n",
                encoding="utf-8")
