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
        extraction = {r["paper_id"]:r["status"] for r in conn.execute("""
            SELECT j.paper_id,j.status FROM ingest_jobs j JOIN papers p USING(paper_id)
            WHERE j.revision=p.active_revision AND j.stage='LLM' AND p.status='READY'""")}
        errors = conn.execute("""SELECT j.stage,j.error_summary,count(*) AS n
            FROM ingest_jobs j JOIN papers p USING(paper_id)
            WHERE j.revision=p.active_revision AND j.status IN ('FAILED','PARTIAL')
            GROUP BY j.stage,j.error_summary ORDER BY n DESC""").fetchall()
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
    llm=Counter(extraction.get(pid,"LLM_PENDING") for pid in expected)
    lines.extend(["## Trích xuất bổ sung bằng Qwen","",
                  f"- Đã hoàn thành **{llm['LLM_COMPLETED']:,} bài**.",
                  *(["- Đã đặt mốc dừng trích xuất bổ sung."] if (ROOT/"kg.pause").exists()
                    else [f"- Đang chờ hoặc đang xử lý · {llm['LLM_PENDING']:,}"]),
                  f"- Một phần · {llm['LLM_PARTIAL']:,}",
                  f"- Lỗi · {llm['LLM_FAILED']:,}", ""])
    for title, counts in [("Chỉ mục", states), ("Đồ thị của các bài đã lập chỉ mục", graph)]:
        lines.extend([f"## {title}", ""])
        lines.extend(f"- {k} · {v}" for k,v in sorted(counts.items()))
        lines.append("")
    if errors:
        lines.extend(["## Lỗi chưa xử lý xong của phiên bản hiện tại", ""])
        for r in errors:
            reason = r["error_summary"] or "Chưa rõ nguyên nhân"
            if reason in ("LLM: ConnectionError", "LLM: ReadError"):
                reason += " (mất kết nối ở lần chạy trước, chờ thử lại)"
            lines.append(f"- {r['stage']} · {reason} · {r['n']} bài")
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
