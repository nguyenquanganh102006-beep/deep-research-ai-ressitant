"""Verify the frozen comparison and generate a two-column report from AI reviews."""
import csv
import hashlib
import json
from pathlib import Path
from statistics import median

BASE = Path("data/benchmark")
B0 = BASE / "qwen35_4b_optimization/b0_frozen_20261215"
FINAL = BASE / "pipeline_repairs/general_qa/trial_final_test_frozen"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        row = json.loads(line)
        key = row.get("id") or row["question_id"]
        if key in result:
            raise ValueError(f"Duplicate {key}")
        result[key] = row
    return result


def check(value, message):
    if not value:
        raise ValueError(message)


def main():
    before, after = [load(x / "manifest.json") for x in (B0, FINAL)]
    for key in ("fixture_sha256", "model_digest", "context", "top_k", "max_contexts", "pdfs"):
        check(before[key] == after[key], key)
    old = rows(B0 / "retry200/combined/reviews.jsonl")
    new = rows(FINAL / "predictions.jsonl")
    scores = rows(FINAL / "grades.jsonl")
    gold = rows(BASE / "curated_v1/test_frozen.jsonl")
    print(f"Generated {len(new)}. Graded {len(scores)}.")
    check(len(old) == 268 and old.keys() == new.keys() == scores.keys() == gold.keys(), "Incomplete")
    for key, row in new.items():
        grade = scores[key]
        check(grade["sha256"] == hashlib.sha256(row.get("answer", "").encode()).hexdigest(), key)
        check(grade["score"] in (0, .5, 1), key)
        check(row["status"] == "completed" or grade["score"] == 0, key)
        expected = set(old[key]["expected_pages"])
        check(expected == {x["page"] for x in gold[key]["evidence"]}, key)
        for entry, points, pages in [(old[key], old[key]["correctness"], old[key]["cited_pages"]),
                                      (row, grade["score"], row.get("citations", []))]:
            entry["points"] = points
            entry["covered"] = bool(expected) and expected <= set(pages)
    report_dir = Path("docs/report")
    report_dir.mkdir(parents=True, exist_ok=True)
    with (report_dir / "scores.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "category", "b0_points", "final_points", "b0_pages_covered",
                         "final_pages_covered", "b0_seconds", "final_seconds"])
        for key in sorted(gold):
            left, right = old[key], new[key]
            writer.writerow([key, gold[key]["category"], left["points"], right["points"],
                             int(left["covered"]), int(right["covered"]),
                             left["pipeline_seconds"], right["pipeline_seconds"]])
    retries = FINAL / "ram-attempts.jsonl"
    attempts = len(retries.read_text(encoding="utf-8").splitlines()) if retries.exists() else 0
    lines = [
        "# Kết quả hỏi đáp trên PDF · B0 và bản tối ưu cuối",
        "",
        f"Đánh giá hồi quy trên 268 câu thuộc {len(after['pdfs'])} PDF, cùng Qwen 3.5 4B, "
        "ngữ cảnh 4.096 token và cùng dữ liệu nguồn. Mỗi câu bắt đầu một hội thoại mới. "
        "Chỉ dùng câu hỏi và PDF khi sinh đáp án. Đáp án tham chiếu dùng ở bước chấm.",
        "",
        "## Các bước cải tiến",
        "",
        "1. Trên nền tìm kiếm BM25 và E5 của B0, điều chỉnh xếp hạng, bổ sung ngữ cảnh lân cận và giữ số trang.",
        "2. Đọc riêng vùng công thức, bảng và mã giả. Đối chiếu ký hiệu, hàng cột và thứ tự thao tác với PDF.",
        "3. Kiểm tra bằng chứng theo từng ý. Khi thiếu dữ kiện, tìm thêm đoạn liên quan và giới hạn kết luận theo nguồn.",
        "4. Nhận diện ý định bằng quy tắc và gọi Qwen khi chưa rõ. Phân biệt tra cứu ngắn, giải thích, so sánh và mã giả. Gắn trích dẫn theo đoạn.",
        "",
        "## Kết quả",
        "",
        "| Nhóm | Số câu | Điểm B0 | Điểm cuối | B0 (%) | Cuối (%) | Chênh lệch (điểm %) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for category, label in [("math","Toán"),("code","Thuật toán và mã giả"),("table","Bảng"),
                            ("unanswerable","Thiếu chứng cứ"),(None,"Tổng")]:
        ids = [k for k in gold if not category or gold[k]["category"] == category]
        n = len(ids)
        a, b = (sum(group[k]["points"] for k in ids) for group in (old, new))
        lines.append(f"| {label} | {n} | {a:g} | {b:g} | {100*a/n:.2f} | {100*b/n:.2f} | {100*(b-a)/n:+.2f} |")
    lines += ["", "| Chỉ số | B0 | Bản cuối |", "|---|---:|---:|"]
    for label, metric in [
        ("Câu hoàn tất", lambda r: r["status"] == "completed"),
        ("Đủ điểm", lambda r: r["points"] == 1),
        ("Đúng một phần", lambda r: r["points"] == .5),
        ("Không đạt", lambda r: r["points"] == 0),
        ("Dẫn đủ trang tham chiếu", lambda r: r["covered"]),
        ("Đủ điểm và dẫn đủ trang", lambda r: r["points"] == 1 and r["covered"]),
    ]:
        counts = [sum(metric(x) for x in records.values()) for records in (old, new)]
        lines.append(f"| {label} | {counts[0]} | {counts[1]} |")
    times = [median(x["pipeline_seconds"] for x in group.values()) for group in (old, new)]
    lines += [f"| Trung vị giây/lượt | {times[0]:.2f} | {times[1]:.2f} |", "",
        "## Cách đọc kết quả", "",
        "- Chấm bằng AI theo thang 1 cho câu đủ ý, 0,5 cho câu đúng một phần và 0 cho câu sai, thiếu ý cốt lõi hoặc lỗi. Tỷ lệ điểm gồm điểm một phần. Đủ trang chỉ xét các trang tham chiếu có trong danh sách trích dẫn.",
        "- B0 dùng kết quả lịch sử đã chấm và chạy bù 34 ca vượt giới hạn 50 trang. Bản cuối chạy mới với trần 200 trang như lượt bù, dùng lại chỉ mục PDF. Không tính thời gian trình duyệt. Khác biệt bộ nhớ đệm và lần thử lại có thể ảnh hưởng thời gian.",
        f"- Bản cuối có {attempts} lượt bị ngắt vì RAM trống xuống dưới 1 GiB. Mỗi câu chỉ tính kết quả hoàn tất. Trung vị loại trừ thời gian của các lượt bị ngắt.",
        "- Đã dùng bộ câu này trong quá trình phân tích lỗi. Kết quả phản ánh hồi quy khi hỏi từng PDF, chưa đo khả năng tổng quát hóa trên bài mới hoặc hỏi toàn kho. Các bước thay đổi được đánh giá chung, không tách riêng mức đóng góp.",
        "", "Xem [hướng dẫn tái lập](RUNBOOK.md)."]
    Path("docs/FINAL_BENCHMARK.md").write_text(chr(10).join(lines)+chr(10), encoding="utf-8")


if __name__ == "__main__":
    main()
