"""Offline paired review. Give the reviewer only blind.jsonl and the source PDFs."""

import argparse
import hashlib
import json
import secrets
from pathlib import Path

DATA = Path("data/benchmark")
BASE = DATA / "pipeline_repairs/general_qa"


def read(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line
    ]


def index(records, key="id"):
    result = {row[key]: row for row in records}
    if len(result) != len(records):
        raise ValueError("duplicate identifier")
    return result


def prepare(split, *, dev_versions=False, regression=False, v7=False, v8=False):
    if v7:
        if split not in ("transfer", "test_frozen"):
            raise ValueError("use --regression for dev and fresh")
        regression = True
    runs = [BASE / f"trial_{mode}_{split}" for mode in ("control", "candidate")]
    if split == "fresh":
        runs = [BASE / f"trial_{mode}_fresh_v6" for mode in ("control", "candidate")]
        frozen = json.loads(
            (BASE / "fresh_v1/manifest.json").read_text(encoding="utf8")
        )
        for part in ("fixtures", "papers", "labels"):
            if (
                hashlib.sha256(
                    (BASE / f"fresh_v1/{part}.jsonl").read_bytes()
                ).hexdigest()
                != frozen[part]
            ):
                raise ValueError("fresh input changed")
    if dev_versions:
        if split != "dev":
            raise ValueError("development comparison only")
        runs = [BASE / f"trial_candidate_dev_v{version}" for version in (4, 5)]
    if regression:
        if split not in {"test_frozen", "transfer", "fresh", "dev"} or dev_versions:
            raise ValueError("regression split")
        suffixes = {"fresh": ("_v6", "_v7"), "dev": ("_v5", "_v7")}.get(
            split, ("", "_v5")
        )
        if v7:
            suffixes = ("_v5", "_v7")
        runs = [BASE / f"trial_candidate_{split}{suffix}" for suffix in suffixes]
    if v8:
        if regression or dev_versions:
            raise ValueError("choose one comparison")
        prior = "v5" if split == "transfer" else "v7"
        runs = [BASE / f"trial_candidate_{split}_{v}" for v in (prior, "v8")]
    manifests = [
        json.loads((root / "manifest.json").read_text(encoding="utf8")) for root in runs
    ]
    if v7:
        frozen = json.loads(
            (BASE / "trial_candidate_dev_v7/manifest.json").read_text(encoding="utf8")
        )
        for k in (
            "code",
            "experimental",
            "model_digest",
            "loop_trace",
            "context",
            "seed",
        ):
            if frozen[k] != manifests[1][k]:
                raise ValueError("V7 settings changed since dev")
    if v8:
        frozen = json.loads(
            (BASE / "trial_candidate_dev_v8/manifest.json").read_text(encoding="utf8")
        )
        for key in (
            "code",
            "experimental",
            "model_digest",
            "context",
            "seed",
            "loop_trace",
        ):
            if manifests[1][key] != frozen[key]:
                raise ValueError("V8 changed after dev")
        for m in manifests:
            m.pop("code")
        flags = ["PROCEDURE_SEARCH"]
        if split == "transfer":
            flags.extend(["TABLE_BLOCKS", "ALGORITHM_BOX"])
        for key in flags:
            if not manifests[1]["experimental"].pop(key):
                raise ValueError("disabled V8 experiment")
        if manifests[0] != manifests[1]:
            raise ValueError("V8 runtime or inputs differ")
    elif v7 or (regression and split in {"fresh", "dev"}):
        for m in manifests:
            m.pop("code")
        for flag in ("ALGORITHM_BOX", "TABLE_BLOCKS"):
            if not manifests[1]["experimental"].pop(flag):
                raise ValueError("V7 feature missing")
        if manifests[0] != manifests[1]:
            raise ValueError("different Corpus inputs or settings")
    elif regression:
        frozen = json.loads(
            (BASE / "trial_candidate_dev_v5/manifest.json").read_text(encoding="utf8")
        )
        if (
            manifests[1]["code"] != frozen["code"]
            or manifests[1]["experimental"] != frozen["experimental"]
        ):
            raise ValueError("V5 changed after dev")
        for m in manifests:
            m.pop("code")
            m.pop("loop_trace", None)
            m.pop("experimental", None)
        if manifests[0] != manifests[1]:
            raise ValueError("different inputs or runtime settings")
    elif dev_versions:
        for m, version in zip(manifests, (4, 5)):
            if m["mode"] != "candidate" or m["experimental"].get(
                "SUPPLEMENT", False
            ) != (version == 5):
                raise ValueError("unexpected experiment")
            m["experimental"].pop("SUPPLEMENT", None)
            m.pop("code")
        if manifests[0] != manifests[1]:
            raise ValueError("development settings differ")
    elif [m.pop("mode") for m in manifests] != ["control", "candidate"] or manifests[
        0
    ] != manifests[1]:
        raise ValueError("incompatible trials")
    fixture = Path(manifests[0]["fixture"])
    if (
        hashlib.sha256(fixture.read_bytes()).hexdigest()
        != manifests[0]["fixture_sha256"]
    ):
        raise ValueError("fixture changed")
    cases = index(read(fixture))
    transfer = split in {"transfer", "fresh"}
    gold = (
        index(read(BASE / f"{split}_v1/labels.jsonl"))
        if transfer
        else index(read(DATA / "curated_v1" / f"{split}.jsonl"), "question_id")
    )
    results = [index(read(root / "predictions.jsonl")) for root in runs]
    if not all(r.keys() == cases.keys() for r in [gold, *results]):
        raise ValueError("missing cases")
    samples, keys = [], []
    for uid, case in cases.items():
        g = gold[uid]
        if not transfer and case["question"] != g["question"]:
            raise ValueError("question mismatch")
        swapped = bool(secrets.randbits(1))
        pair = []
        for run in results[:: -1 if swapped else 1]:
            r = run[uid]
            regions = []
            for k in ("table_evidence", "procedure_evidence", "formula_evidence"):
                source = r.get(k)
                if isinstance(source, dict):
                    for region in source.get("regions", [source]):
                        if "bbox" in region:
                            regions.append(
                                {key: region.get(key) for key in ("page", "bbox")}
                            )
            pair.append(
                {
                    "answer": r.get("answer", ""),
                    "pages": r.get("citations", []),
                    "regions": regions,
                    "error": r["status"] != "completed",
                }
            )
        token = secrets.token_hex(10)
        samples.append(
            {
                "token": token,
                "question": case["question"],
                "pdf": case["pdf_path"],
                "reference": g["reference"] if transfer else g["reference_answer"],
                "evidence": [g["page"]]
                if transfer
                else sorted({e["page"] for e in g["evidence"]}),
                "checks": g.get("expected_reasoning_checks", []),
                "A": pair[0],
                "B": pair[1],
            }
        )
        keys.append(
            {
                "token": token,
                "id": uid,
                "category": g["category"],
                "candidate": "A" if swapped else "B",
            }
        )
    secrets.SystemRandom().shuffle(samples)
    folder = BASE / ("paired_dev_v4_v5" if dev_versions else f"paired_{split}")
    if regression:
        folder = BASE / (
            {"fresh": "paired_fresh_v6_v7", "dev": "paired_dev_v5_v7"}.get(
                split, f"paired_{split}_v3_v5"
            )
        )
    if v7:
        folder = BASE / f"paired_{split}_v5_v7"
    if v8:
        folder = BASE / f"paired_{split}_{prior}_v8"
    folder.mkdir(exist_ok=False)
    for name, records in (("key", keys), ("blind", samples)):
        with (folder / f"{name}.jsonl").open("x", encoding="utf8") as out:
            for row in records:
                print(json.dumps(row, ensure_ascii=False), file=out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("transfer", "dev", "test_frozen", "fresh"))
    parser.add_argument("--dev-versions", action="store_true")
    parser.add_argument("--regression", action="store_true")
    parser.add_argument("--v7", action="store_true")
    parser.add_argument("--v8", action="store_true")
    args = parser.parse_args()
    prepare(
        args.split,
        dev_versions=args.dev_versions,
        regression=args.regression,
        v7=args.v7,
        v8=args.v8,
    )
