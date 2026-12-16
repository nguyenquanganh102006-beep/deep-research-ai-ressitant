"""Unblind completed paired reviews and summarize per paper and per category."""

import argparse
import json
from datetime import datetime
from math import ceil
from statistics import mean

from scripts.general_qa_blind import BASE, index, read

MODES = ("control", "candidate")


def unblind(samples, keys, reviews, predictions):
    if not samples.keys() == keys.keys() == reviews.keys():
        raise ValueError("review coverage")
    if any(
        set(run) != {k["id"] for k in keys.values()} for run in predictions.values()
    ):
        raise ValueError("prediction coverage")
    for token, sample in samples.items():
        key = keys[token]
        uid = key["id"]
        category = key["category"]
        row = {
            "id": uid,
            "paper": sample["pdf"],
            "category": "negative" if category == "unanswerable" else category,
        }
        for mode in MODES:
            side = key["candidate"]
            if mode == "control":
                side = {"A": "B", "B": "A"}[side]
            reply = sample[side]
            pred = predictions[mode][uid]
            if (reply["answer"], reply["pages"], reply["error"]) != (
                pred.get("answer", ""),
                pred.get("citations", []),
                pred["status"] != "completed",
            ):
                raise ValueError("prediction changed")
            review = reviews[token][side]
            score = review["score"]
            if (
                type(score) not in (int, float)
                or score not in (0, 0.5, 1)
                or (reply["error"] and score)
            ):
                raise ValueError("score")
            if (
                type(review["refusal"]) is not bool
                or type(review["supported"]) is not bool
            ):
                raise ValueError("review flags")
            complete = bool(sample["evidence"]) and set(sample["evidence"]).issubset(
                reply["pages"]
            )
            row[mode] = {
                "score": score,
                "error": reply["error"],
                "full_pages": score == 1 and complete,
                "grounded": score == 1
                and complete
                and review["supported"]
                and not pred.get("invalid_citations"),
                "false_refusal": row["category"] != "negative" and review["refusal"],
                "seconds": max(
                    0, pred["pipeline_seconds"] - pred.get("ingest_seconds", 0)
                ),
                "min_ram": pred.get("minimum_available_ram_bytes"),
            }
        row["delta"] = row["candidate"]["score"] - row["control"]["score"]
        yield row


def summarize(rows):
    papers = {}
    for row in rows:
        papers.setdefault(row["paper"], []).append(row)
    scores = {
        paper: {mode: mean(r[mode]["score"] for r in group) for mode in MODES}
        for paper, group in papers.items()
    }
    stats = {
        "n": len(rows),
        "up": sum(r["delta"] > 0 for r in rows),
        "same": sum(r["delta"] == 0 for r in rows),
        "down": sum(r["delta"] < 0 for r in rows),
        "papers": scores,
        "improved_papers": sum(s["candidate"] > s["control"] for s in scores.values()),
    }
    for mode in MODES:
        all_rows = [r[mode] for r in rows]
        ok = [r for r in all_rows if not r["error"]]
        times = sorted(r["seconds"] for r in ok)
        stats[mode] = dict(
            points=sum(r["score"] for r in all_rows),
            completed=len(ok),
            mean_success=mean(r["score"] for r in ok) if ok else None,
            paper_mean=mean(s[mode] for s in scores.values()),
            p95_seconds=times[ceil(0.95 * len(times)) - 1] if times else None,
            min_ram_bytes=min(
                (r["min_ram"] for r in all_rows if r["min_ram"] is not None),
                default=None,
            ),
            **{
                name: sum(r[name] for r in all_rows)
                for name in ("full_pages", "grounded", "false_refusal")
            },
        )
    return stats


def timing(folder):
    """Measure elapsed time up to last checkpoint, including retries and pauses."""
    rows = read(folder / "predictions.jsonl")
    retries = folder / "ram-attempts.jsonl"
    attempts = rows + (read(retries) if retries.exists() else [])
    starts = [datetime.fromisoformat(r["start"]).timestamp() for r in attempts]
    ends = [
        start + r["pipeline_seconds"] for start, r in zip(starts, attempts, strict=True)
    ]
    elapsed = max(ends) - min(starts)
    hot = [
        r["pipeline_seconds"]
        for r in rows
        if "ingest_seconds" not in r and r["status"] == "completed"
    ]
    return {
        "count": len(rows),
        "ram_retries": len(attempts) - len(rows),
        "elapsed_seconds": round(elapsed, 3),
        "elapsed_per_case": round(elapsed / len(rows), 3) if rows else None,
        "in_memory_cases": len(hot),
        "in_memory_mean": round(mean(hot), 3) if hot else None,
        "ingest_seconds_all_attempts": sum(
            r.get("ingest_seconds", 0) for r in attempts
        ),
        "reported_load_seconds_all_attempts": sum(
            r.get("ollama_load_seconds") or 0 for r in attempts
        ),
        "load_records": sum(r.get("ollama_load_seconds") is not None for r in attempts),
        "gaps_seconds": round(
            elapsed - sum(r["pipeline_seconds"] for r in attempts), 3
        ),
    }


def report(split):
    folder = BASE / f"paired_{split}"
    suffix = "_v6" if split == "fresh" else ""
    runs = {
        mode: index(read(BASE / f"trial_{mode}_{split}{suffix}/predictions.jsonl"))
        for mode in MODES
    }
    rows = list(
        unblind(
            *(
                index(read(folder / f"{name}.jsonl"), "token")
                for name in ("blind", "key", "reviews")
            ),
            runs,
        )
    )
    stats = {
        "all": summarize(rows),
        "timing": {
            mode: timing(BASE / f"trial_{mode}_{split}{suffix}") for mode in MODES
        },
    }
    for category in sorted({r["category"] for r in rows}):
        stats[category] = summarize([r for r in rows if r["category"] == category])
    (folder / "paired_scores.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf8"
    )
    (folder / "summary.json").write_text(json.dumps(stats, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("dev", "transfer", "test_frozen", "fresh"))
    report(parser.parse_args().split)
