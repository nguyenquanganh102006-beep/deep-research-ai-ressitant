> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Nghiem thu app RTX 4050

V2 uses 16 cases per model across PDF upload and Corpus C, with four cases per category.

| Model | Completed | Rubric | Ollama p50 | Pipeline p50 | Expected page in retrieval | Cases with valid citation |
|---|---:|---:|---:|---:|---:|---:|
| Qwen 3.5 2B | 16/16 | 0.344 | 3.14 s | 4.11 s | 11/14 | 13/16 |
| Qwen 3.5 4B | 16/16 | 0.563 | 5.09 s | 5.87 s | 11/14 | 14/16 |

4B is the default. It completed all cases without OOM or timeout and scored higher. Two abstentions omitted citations; all emitted citation pages were renderable in the source PDFs. Correct page references can still accompany incorrect answers. Reference scores are AI-reviewed. Pipeline timing includes resource sampling and is not browser timing. V2 used warm upload indexes. Raw V1/V2 runs, rubric receipts and stage percentiles are local under data/benchmark/app_acceptance_4050.

## Fixed evidence comparison

Both models completed 16/16 from the same text and image packet. AI rubric means: 2b 0.469, 4b 0.625. See summary_fixed_v1.json under the local acceptance directory.

## Reproduce the local runs

From the repository root, use the project virtual environment. Run each model separately and unload it with ollama stop before the next run. Choose fresh output paths.

```powershell
$r = "data/benchmark/app_acceptance_4050"
.\.venv\Scripts\python.exe -m scripts.run_app_acceptance_4050 --cases "$r/cases_v1.jsonl" --out "$r/e2e_2b_new.jsonl" --model qwen3.5:2b
ollama stop qwen3.5:2b
.\.venv\Scripts\python.exe -m scripts.run_app_acceptance_4050 --cases "$r/cases_v1.jsonl" --out "$r/e2e_4b_new.jsonl" --model qwen3.5:4b
.\.venv\Scripts\python.exe -m scripts.run_app_fixed_evidence_4050
```

The fixed-evidence command resumes its versioned local outputs if they already exist.

## Cold upload baseline

For the nine-page arXiv 1406.2661v1 PDF, the first ingestion created 22 chunks. Parsing took 2.060 s, chunking 0.017 s, embedding 52.252 s and total ingestion 54.355 s. The later cache-hit check succeeded. This is a single cold observation that includes initial embedding model setup.

## Resource snapshots

RAM and VRAM below are highest sampled values before or after a case. Peaks between samples may be higher.

| Model | RAM used sampled max | VRAM used sampled max | Pipeline p95 | Pipeline max |
|---|---:|---:|---:|---:|
| Qwen 3.5 2B | 12382 MiB | 2942 MiB | 12.34 s | 31.60 s |
| Qwen 3.5 4B | 15170 MiB | 3687 MiB | 13.55 s | 33.96 s |

## Edge browser smoke

A local Edge session searched arXiv 1201.3593, selected the indexed paper, submitted a question and displayed its citation image. Catalog result reached the DOM in 0.48 s. Submit to visible answer took 33.02 s (Backend: 32.69s). The citation preview loaded an image for page 3 of the selected PDF. This is one browser observation, with no latency percentile inferred.

The separate PDF upload smoke used 1406.2661v1.pdf, an existing cached document. Edge submitted a question through the upload chat UI and displayed the 4B answer after 4.98 s. This is a warm browser observation.

## Local snapshots

Verified Catalog V1 with 100,884 work records and Corpus V1 with 2,000 papers and 96,922 chunks. Opening both SQLite databases and executing the three counts took 0.250 s in one sample. The smoke set includes both indexed and metadata-only papers.

## Citation content audit

A manual AI review of the main claim distinguished citation presence from factual support. 2B had 5 supported, 8 unsupported and 3 unrated cases. 4B had 7 supported, 6 unsupported and 3 unrated cases. Unrated includes absent citations or mixed claims. This review does not rate every auxiliary statement. Row-level decisions are in citation_audit_v2.jsonl.

## Browser regression budgets

For the next repeated smoke on this machine, use 2 s for Catalog lookup, 45 s for the first Corpus answer after startup, and 15 s for a warm Corpus answer. These are regression budgets for the same query and machine, derived after collecting the initial browser observations. They are not prerequisites applied retroactively to V2.

The repeated warm Edge smoke met both budgets: Catalog 0.14 s and visible answer 3.92 s. The source preview loaded again for PDF page 3. The Catalog release directory is 716,835,267 bytes and Corpus index directory is 1,091,941,748 bytes, excluding raw Corpus PDFs.

## Generation settings and abstention

V2 ran 2B then 4B, with 4096 context, temperature 0.15, thinking disabled and a 220 token output limit. These are app settings. We retained them after checking the longest observed prompts.

- 2B: four longest prompts 3308?3890 tokens, 0/4 truncated. For the four negative cases, 1 clean abstentions, 1 partial, 2 wrong.
- 4B: four longest prompts 3308?3890 tokens, 0/4 truncated. For the four negative cases, 4 clean abstentions, 0 partial, 0 wrong.
- The answerable Corpus equation case missed the gold evidence page. 4B abstained on the supplied evidence, while 2B asserted the wrong penalty. Both score zero end to end. Only 4B abstained.

## Catalog to Corpus identity

All 2,000 indexed paper IDs match Catalog keys exactly. The Corpus rows retain versioned IDs and PDF hashes. 98,884 Catalog records have no matching paper in this Corpus snapshot. Verified normalized DOI lookup against a published Catalog row.

An explicit Ollama unload followed by an empty model list confirmed the cold-model setup. The repeated Edge request passed at 18.72 s, with Catalog lookup 1.15 s. A separate request with 4B already loaded took 3.41 s. Both opened page 3. The Streamlit process and its embedding cache were reused. Disk, starting RAM and release manifest hashes are in browser_cold_environment_v1.json.

## Embedding startup improvement

On the first V3 question in each fresh Python process, the same cached upload and ordered retrieval IDs were used. Retrieval including embedding initialization went from 61.77 s before cache-first loading to 11.60 s after it. Both runs use the same CPU embedding model. Ollama model timing was excluded from this comparison. These are single observations, and the earlier run incurred an HF network request.

## V3 telemetry

| Model | Cases | Pipeline p50 / p95 / max | RAM sampled max | VRAM sampled max |
|---|---:|---:|---:|---:|
| 2B | 16/16 | 4.24 / 23.76 / 75.76 s | 13181 MiB | 2942 MiB |
| 4B | 16/16 | 5.79 / 12.10 / 28.10 s | 15682 MiB | 3687 MiB |

Each run records initial disk and RAM, model and fixture digests, release manifest hashes, stage percentiles, placement and response status. RAM and VRAM maxima use before/after samples. The first 2B request used the original embedding loader while 4B used the cache-first implementation. Use V2 for the model comparison and V3 to diagnose startup. Browser timing is measured separately by the Edge smoke.
