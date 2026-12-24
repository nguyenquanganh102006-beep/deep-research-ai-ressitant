"""Write a local operational snapshot without dumping documents or questions."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import time

from src.structured import db
from src.structured.ingest import MANIFEST, ROOT, read_rows, revision_of


def report(manifest=MANIFEST):
    expected = {p["paper_id"]: revision_of(p) for p in read_rows(manifest)}
    with db.connect() as conn:
        actual = {p["paper_id"]: p for p in conn.execute(
            "SELECT paper_id, active_revision, status, graph_status FROM papers")}
        errors = conn.execute("""SELECT j.paper_id,stage,attempts,error_summary FROM ingest_jobs j
            WHERE j.status IN ('FAILED','PARTIAL') ORDER BY j.started_at DESC LIMIT 20""").fetchall()
    states, graph = Counter(), Counter()
    for pid, rev in expected.items():
        paper = actual.get(pid)
        state = paper["status"] if paper else "UNIMPORTED"
        if state == "READY":
            if rev == paper["active_revision"]:
                graph[paper["graph_status"]] += 1
            else:
                state = "OLD_REVISION"
        states[state] += 1
    t = datetime.now(timezone(timedelta(hours=7)))
    lines = ["# Tiến độ kho nghiên cứu", "", f"Cập nhật lúc {t:%H:%M:%S %d/%m/%Y} (Asia/Saigon).", "",
             f"- Tìm kiếm được **{states['READY']:,}/{len(expected):,} bài** đúng phiên bản.",
             f"- Đồ thị sẵn sàng cho **{graph['READY']:,}/{len(expected):,} bài**.",
             f"- Có {len(actual.keys()-expected.keys())} bài ngoài manifest.", ""]
    for title, counts in [("Chỉ mục", states), ("Đồ thị của các bài đã lập chỉ mục", graph)]:
        lines.extend([f"## {title}", ""])
        lines.extend(f"- {k} · {v}" for k,v in sorted(counts.items()))
        lines.append("")
    if errors:
        lines.extend(["## Các công việc lỗi gần nhất, kể cả phiên bản cũ", ""])
        lines.extend(f"- {r['paper_id']} · {r['stage']} · {r['error_summary']} · {r['attempts']} lần" for r in errors)
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", type=int, default=0, help="Seconds between snapshots")
    parser.add_argument("--output", type=Path, default=ROOT/"PROGRESS.md")
    options = parser.parse_args()
    while True:
        text = report()
        options.output.write_text(text, encoding="utf8")
        if not options.watch:
            print(text)
            break
        time.sleep(max(options.watch,10))
