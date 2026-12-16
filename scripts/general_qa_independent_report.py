"""Validate each independent quote against its actual PDF region, offline."""

import json
import math
from collections import Counter
from statistics import mean

import pymupdf

from general_qa.claim_audit import flags
from general_qa.independent import norm
from scripts.general_qa_blind import BASE, DATA, index, read


def verify(pdf, row):
    anchors = []
    for c in row.get("claims", []):
        found = []
        quote = norm(c.get("quote", ""))
        for i in c["sources"]:
            region = row["sources"][i - 1]
            page = pdf[region["page"] - 1]
            rect = pymupdf.Rect(region["bbox"])
            if len(quote) < 6 or rect.is_empty or not page.rect.contains(rect):
                continue
            raw = page.get_text(clip=rect + (-1, -1, 1, 1))
            if quote in norm(raw):
                found.append(i)
        anchors.append(found)
    return anchors


def missing(r):
    return any(c["status"] in ("missing", "ambiguous") for c in r.get("claims", []))


def main():
    folder = BASE / "trial_candidate_dev"
    cases = index(read(DATA / "qwen35_4b_optimization/fixtures_v1/dev.jsonl"))
    drafts = index(read(folder / "predictions.jsonl"))
    labels = index(read(DATA / "curated_v1/dev.jsonl"), "question_id")
    records = index(read(folder / "independent_review.jsonl"))
    if not labels.keys() == cases.keys() == records.keys() == drafts.keys():
        raise ValueError("incomplete experiment")
    groups = {}
    checks = []
    for uid, r in records.items():
        assert (
            set(r["prompt"]) == {"question", "evidence"}
            and r["prompt"]["question"] == cases[uid]["question"]
        )
        with pymupdf.open(cases[uid]["pdf_path"]) as pdf:
            anchors = verify(pdf, r)
        label = labels[uid]
        expected = {e["page"] for e in label["evidence"]}
        verified_pages = {
            r["sources"][i - 1]["page"] for claim in anchors for i in claim
        }
        anchored = bool(anchors) and all(anchors)
        decision = missing(r)
        disagreement = bool(
            r.get("claims") and drafts[uid].get("claims")
        ) and decision != missing(drafts[uid])
        issues = [
            flags(c, [c["quote"]] if ids else [])
            for c, ids in zip(r.get("claims", []), anchors)
        ]
        checks.append(
            {
                "id": uid,
                "pdf_links": anchors,
                "issues": issues,
                "missing_changed": disagreement,
                "verified_pages": sorted(verified_pages),
            }
        )
        group = groups.setdefault(label["category"], Counter())
        group.update(issue for claim in issues for issue in claim)
        group.update(
            n=1,
            clean=anchored and not any(issues),
            claims=len(anchors),
            linked_claims=sum(bool(ids) for ids in anchors),
            all_pdf=anchored,
            accepted=anchored and r["status"] == "reviewed",
            disagree=disagreement,
            target_pages=bool(expected) and expected <= verified_pages,
            missing=decision,
        )
    times = sorted(r["seconds"] for r in records.values())
    samples = folder / "independent_vram.csv"
    vram = (
        [
            int(line.split(",")[-1])
            for line in (folder / "independent_vram.csv")
            .read_text(encoding="utf-8-sig")
            .splitlines()
            if line.strip()
        ]
        if samples.exists()
        else []
    )
    report = {
        "groups": groups,
        "status": Counter(r["status"] for r in records.values()),
        "mean": mean(times),
        "cold_s": [
            r["seconds"] for r in records.values() if r.get("load_seconds", 0) >= 1
        ],
        "warm_mean": mean(
            r["seconds"]
            for r in records.values()
            if r.get("load_seconds", 0) < 1 and not r.get("ram_stops")
        ),
        "p50": times[math.ceil(len(times) * 0.5) - 1],
        "p95": times[math.ceil(len(times) * 0.95) - 1],
        "ram_stops": sum(len(r.get("ram_stops", [])) for r in records.values()),
        "min_ram_gib": min(
            v
            for r in records.values()
            for v in [r["minimum_available_ram_bytes"], *r.get("ram_stops", [])]
        )
        / 2**30,
        "sampled_gpu_mib": max(vram, default=None),
    }
    (folder / "independent_checks.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in checks), encoding="utf8"
    )
    (folder / "independent_summary.json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )
    print(report)


if __name__ == "__main__":
    main()
