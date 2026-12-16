"""Offline physical checks and reference overlap. Never treat overlap as correctness."""

import json
from collections import Counter
from statistics import mean, median

import pymupdf

from general_qa.claim_audit import flags
from general_qa.independent import norm
from scripts.general_qa_blind import BASE, DATA, index, read


def check_line(pdf, line):
    page = pdf[line["page"] - 1]
    box = pymupdf.Rect(line["bbox"])
    if box.is_empty or not page.rect.contains(box):
        return False
    words = page.get_text("words", clip=box + (-0.2, -0.2, 0.2, 0.2))
    return norm(line["quote"]) in norm(" ".join(w[4] for w in words))


def overlap(line, evidence):
    a = norm(line["quote"]).casefold()
    for item in evidence:
        if line["page"] != item["page"]:
            continue
        b = norm(item["quote"]).casefold()
        if len(a) >= 8 and any(a[i : i + 8] in b for i in range(len(a) - 7)):
            return True
    return False


def main():
    folder = BASE / "trial_candidate_dev"
    cases = index(read(DATA / "qwen35_4b_optimization/fixtures_v1/dev.jsonl"))
    labels = index(read(DATA / "curated_v1/dev.jsonl"), "question_id")
    records = index(read(folder / "line_review.jsonl"))
    if not labels.keys() == cases.keys() == records.keys():
        raise ValueError("incomplete dev")
    groups = {}
    details = []
    for uid, r in records.items():
        label = labels[uid]
        group = groups.setdefault(label["category"], Counter())
        checks = []
        with pymupdf.open(cases[uid]["pdf_path"]) as pdf:
            for c in r.get("claims", []):
                selected = [r["sources"][i - 1] for i in c["sources"]]
                verified = [s for s in selected if check_line(pdf, s)]
                checks.append(
                    {
                        "physical": bool(verified) and len(verified) == len(selected),
                        "overlap": any(overlap(s, label["evidence"]) for s in verified),
                        "issues": flags(c, [s["quote"] for s in verified]),
                    }
                )
        details.append({"id": uid, "checks": checks})
        expected = {e["page"] for e in label["evidence"]}
        group.update(
            n=1,
            claims=len(checks),
            physical=sum(c["physical"] for c in checks),
            all_physical=bool(checks) and all(c["physical"] for c in checks),
            any_overlap=any(c["overlap"] for c in checks),
            all_overlap=bool(checks) and all(c["overlap"] for c in checks),
            pages=bool(expected) and expected <= set(r.get("citations", [])),
        )
    times = sorted(r["seconds"] for r in records.values())
    report = {
        "groups": groups,
        "status": Counter(r["status"] for r in records.values()),
        "mean": mean(times),
        "median": median(times),
        "p95": times[113],
        "ram_stops": sum(len(r.get("ram_stops", [])) for r in records.values()),
    }
    (folder / "line_checks.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in details), encoding="utf8"
    )
    (folder / "line_summary.json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )
    print(report)


if __name__ == "__main__":
    main()
