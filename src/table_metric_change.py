"""Resolve named score columns and calculate changes from the printed cells."""

import re
from decimal import Decimal

import pymupdf

from src.scan_table import _word_rows


_COMPARISON = re.compile(r"\b(?:tăng|giảm|cải thiện|đối chiếu|change|improv\w*|increas\w*|decreas\w*)\b", re.I)
_STEPS_RANGE = re.compile(r"\b(?:từ|from)\s+(?:mốc\s+)?(\d+[km]?)\s+(?:đến|tới|to)\s+(\d+[km]?)\s+(?:bước|steps?)\b", re.I)
_STEP_HEADER = {"steps", "step", "bước"}
_CONTEXT_HEADER = _STEP_HEADER | {"model", "models", "data", "bsz", "time", "batch"}
_SIZE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:gb|mb|tb)\b", re.I)
_VALUE = r"[+−-]?\d+(?:\.\d+)?"
_SCORE = re.compile(rf"{_VALUE}(?:/{_VALUE})?%?")
_NUMBER = re.compile(r"^[+−-]?\d")
_METRIC = re.compile(r"^[a-z][\w.-]*$", re.I)
_VERSUS = re.compile(r"\b(?:so với|vs\.?|compared (?:to|with))\b", re.I)
_ALL = re.compile(r"\b(?:mọi|tất cả|all|every)\b", re.I)
_IMPROVEMENT = re.compile(r"\b(?:tốt hơn|tăng|cải thiện|improv\w*|increas\w*)\b", re.I)
_MORE_DATA = re.compile(r"\b(?:thêm dữ liệu|additional (?:training )?data)\b", re.I)
_PAIR_ORDER = re.compile(r"\b(F1|EM)\s*(?:and|/)\s*(F1|EM) for each (SQuAD)\b", re.I)
_PAIR_GLOBAL = re.compile(r"\b(?:here and everywhere else|throughout (?:this paper|the tables)|all tables)\b", re.I)
_EXPLANATION = re.compile(r"\b(?:vì sao|tại sao|why|giải thích)\b", re.I)
_RATE = re.compile(r"(\d+(?:[.,]\d+)?)%")
_BASELINE = re.compile(r"\b(?:uncalibrated|chưa hiệu chuẩn|trước hiệu chuẩn)\b", re.I)
_TEMPERATURE = re.compile(r"\b(?:temperature scaling|hiệu chỉnh nhiệt độ)\b", re.I)


def find_relative_calibration_drop(pdf_path, table, question):
    """Verify the requested before/after percentages in the same calibration row."""
    caption = table["content"].partition("\n\n")[0]
    if not table.get("body_bbox") or not re.search(r"\bECE\b", caption, re.I):
        return None
    if not _BASELINE.search(question) or not _TEMPERATURE.search(question) or not re.search(
        r"\b(?:relative reduction|relative drop|mức giảm tương đối)\b", question, re.I,
    ):
        return None
    values = [Decimal(v.replace(",", ".")) for v in _RATE.findall(question)]
    if len(values) != 2 or not 0 <= values[1] < values[0] <= 100:
        return None
    n = table["page_start"]
    with pymupdf.open(pdf_path) as document:
        rows = _word_rows(document[n - 1].get_text("words", clip=pymupdf.Rect(table["body_bbox"])))
    headings = []
    for index, (_, words) in enumerate(rows):
        before = [word for word in words if word[4].casefold() == "uncalibrated"]
        after = [(left[0], left[1], right[2]) for left, right in zip(words, words[1:])
                 if left[4].casefold() in {"temp.", "temperature"} and right[4].casefold() == "scaling"]
        if len(before) == len(after) == 1:
            headings.append((index, before[0], after[0]))
    if len(headings) != 1:
        return None
    index, before, after = headings[0]
    matches = []
    for _, row in rows[index + 1:]:
        label = " ".join(word[4] for word in row if word[2] < before[0])
        cells = [_RATE.fullmatch(_column_cell(row, header)) for header in (before, after)]
        if label and _mentions(question.casefold(), label) and all(cells):
            if values == [Decimal(cell[1].replace(",", ".")) for cell in cells]:
                matches.append(label)
    if len(matches) != 1:
        return None
    start, end = values
    difference = start - end
    relative = difference * 100 / start
    return (
        f"ECE giảm từ {str(start).replace('.', ',')}% xuống {str(end).replace('.', ',')}%, "
        f"tức giảm tuyệt đối {str(difference).replace('.', ',')} điểm phần trăm "
        f"và giảm tương đối khoảng {f'{relative:.2f}'.replace('.', ',')}% so với mức chưa hiệu chuẩn [Trang {n}]."
    )


def find_table_metric_change(pdf_path, table, question):
    """Calculate when the rate columns, two contrasting rows and any pair order are clear."""
    if not table.get("body_bbox") or not _COMPARISON.search(question) or _EXPLANATION.search(question):
        return None
    if _ALL.search(question) and not (_IMPROVEMENT.search(question) and _MORE_DATA.search(question)):
        return None
    q = question.casefold()
    n = table["page_start"]
    with pymupdf.open(pdf_path) as document:
        page = document[n - 1]
        rows = _word_rows(page.get_text("words", clip=pymupdf.Rect(table["body_bbox"])))
        matches = []
        for index, (y, header) in enumerate(rows[:-2]):
            columns = [word for word in header if _METRIC.fullmatch(word[4]) and word[4].casefold() not in _CONTEXT_HEADER
                       and _mentions(q, word[4])]
            if not columns or any(_NUMBER.match(word[4]) for word in header) or rows[index + 1][0] - y > 28:
                continue
            labeled = _score_rows(rows[index + 1:], columns)
            if pair := _select_rows(q, header, labeled):
                matches.append((header, sorted(columns, key=lambda word: q.index(word[4].casefold())), pair))
        if len(matches) != 1:
            return None
        header, columns, (before, after) = matches[0]
        bbox = list(table["bbox"])
        bbox[1] = max(bbox[1], min(word[1] for word in header) - 12)
        regions = [{"page": n, "bbox": bbox, "label": "Bảng điểm nguồn"}]
        changes = []
        for col in columns:
            first, second = before[2][col], after[2][col]
            name = col[4]
            if "/" in first or "/" in second:
                found = _paired_scores(document, name, q, first, second)
                if found is None:
                    return None
                metric, first, second, source = found
                name = f"{name} {metric}"
                if source not in regions:
                    regions.append(source)
            if first.endswith("%") != second.endswith("%"):
                return None
            left = Decimal(first.rstrip("%").replace("−", "-"))
            right = Decimal(second.rstrip("%").replace("−", "-"))
            changes.append((name, left, right, first.endswith("%")))
    return _format_changes(q, header, before, after, changes, regions)


def _mentions(question, label):
    return bool(re.search(rf"(?<![\w.-]){re.escape(label.casefold())}(?![\w-]|\.\w)", question))


def _column_cell(row, col):
    matches = [word[4] for word in row if col[0] - 2 < (word[0] + word[2]) / 2 < col[2] + 2]
    return matches[0] if len(matches) == 1 else ""


def _score_rows(rows, columns):
    scored = []
    group = ""
    for _, words in rows:
        row = {col: _column_cell(words, col) for col in columns}
        if not all(_SCORE.fullmatch(value) for value in row.values()):
            if len(words) == 1 and not _NUMBER.match(words[0][4]):
                group = words[0][4]
            continue
        label = []
        for word in words:
            if _NUMBER.match(word[4]):
                break
            label.append(word[4])
        scored.append((" ".join(label), words, row, group))
    return scored


def _select_rows(question, header, rows):
    if match := _STEPS_RANGE.search(question):
        steps = [word for word in header if word[4].casefold() in _STEP_HEADER]
        if len(steps) != 1:
            return None
        sizes = {size.replace(" ", "") for size in _SIZE.findall(question)}
        groups = {row[3] for row in rows if row[3] and _mentions(question, row[3])}
        selected = [
            [row for row in rows if _column_cell(row[1], steps[0]).casefold() == number
             and sizes <= {word[4].casefold() for word in row[1]}
             and (not groups or row[3] in groups)]
            for number in match.groups()
        ]
        if all(len(group) == 1 for group in selected) and selected[0][0][3] == selected[1][0][3]:
            return selected[0][0], selected[1][0]
        return None
    if match := _VERSUS.search(question):
        to_rows = [row for row in rows if row[0] and _mentions(question[:match.start()], row[0])]
        from_rows = [row for row in rows if row[0] and _mentions(question[match.end():], row[0])]
        if len(from_rows) == len(to_rows) == 1 and from_rows[0] != to_rows[0]:
            return from_rows[0], to_rows[0]
    if _ALL.search(question) and _IMPROVEMENT.search(question) and _MORE_DATA.search(question) and len(rows) == 2:
        rows_by_name = {row[0].casefold(): row for row in rows}
        if set(rows_by_name) == {"no additional data", "with additional data"}:
            return rows_by_name["no additional data"], rows_by_name["with additional data"]
    return None


def _paired_scores(document, column, question, first, second):
    if first.count("/") != 1 or second.count("/") != 1:
        return None
    definitions = {}
    for page in document:
        for block in page.get_text("blocks", flags=pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES):
            text = " ".join(block[4].split())
            order = _PAIR_ORDER.search(text)
            if not order or not _PAIR_GLOBAL.search(text) or not column.casefold().startswith(order[3].casefold()):
                continue
            pair = (order[1].upper(), order[2].upper())
            definitions.setdefault(pair, {
                "page": page.number + 1, "bbox": list(block[:4]), "label": "Thứ tự các điểm trong ô",
            })
    if len(definitions) != 1:
        return None
    pair, source = next(iter(definitions.items()))
    matches = [(index, name) for index, name in enumerate(pair) if _mentions(question, name)]
    if len(matches) != 1:
        return None
    index, metric = matches[0]
    return metric, first.split("/")[index], second.split("/")[index], source


def _format_changes(question, header, before, after, changes, regions):
    def number(value):
        return format(value.normalize(), "f").replace(".", ",")

    details = []
    for name, left, right, percent in changes:
        if left == right:
            details.append(f"{name} giữ nguyên ở {number(left)}{'%' if percent else ''}")
            continue
        direction = "tăng" if right > left else "giảm"
        suffix = "%" if percent else ""
        unit = "điểm phần trăm" if percent else "điểm"
        details.append(
            f"{name} {direction} {number(abs(right - left))} {unit} "
            f"({number(left)}{suffix} → {number(right)}{suffix})"
        )
    prefix = ""
    if _ALL.search(question):
        if not any(right < left for _, left, right, _ in changes):
            return None
        prefix = "Không. "
    elif step_range := _STEPS_RANGE.search(question):
        prefix = f"Từ {step_range[1].upper()} đến {step_range[2].upper()} bước, "
    elif before[0] and after[0]:
        reference, target = before[0], after[0]
        for name, row in ((reference, before), (target, after)):
            values = {col[4].casefold(): _column_cell(row[1], col) for col in header}
            if values.get("steps") and values.get("time"):
                if name == reference:
                    reference += f" ({values['steps']} bước, {values['time']})"
                else:
                    target += f" ({values['steps']} bước, {values['time']})"
        prefix = f"Với {target} so với {reference}, "
    citations = " ".join(f"[Trang {n}]" for n in dict.fromkeys(src["page"] for src in regions))
    return prefix + ", ".join(details) + f" {citations}.", regions
