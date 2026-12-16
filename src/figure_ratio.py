"""Compare training steps after verifying both published figure cells."""

import re
from decimal import Decimal

import pymupdf

from src.formula_evidence import _superscript_text


_FIGURE = re.compile(r"\b(?:figure|fig\.?|hình)\s+(\d+)\b", re.I)
_NAME = r"[A-Za-z][A-Za-z0-9_-]{1,48}"
_RATIO = re.compile(rf"\b(?:ratio|tỷ lệ|tỉ số)\s+(?P<numerator>{_NAME})\s*/\s*(?P<denominator>{_NAME})\b", re.I)
_AMOUNT = r"(\d+(?:\.\d+)?)\s+(million|billion|triệu|tỷ)\s+(?:(?:training )?steps?|bước(?: huấn luyện)?)"
_EXPONENTS = {"million": "6", "triệu": "6", "billion": "9", "tỷ": "9"}
_PERCENT = re.compile(r"\b\d{1,3}(?:\.\d+)?%")
_CELL = re.compile(r"(\d+(?:\.\d+)?)\s*[·×]\s*10\^\{(\d+)\}")


def calculate_figure_step_ratio(question, pdf_path):
    """Calculate a ratio from two rounded counts with a common threshold and scale."""
    figures = set(_FIGURE.findall(question))
    ratio = _RATIO.search(question)
    thresholds = set(_PERCENT.findall(question))
    if len(figures) != 1 or ratio is None or len(thresholds) != 1:
        return None
    labels = ratio.group("numerator", "denominator")
    if labels[0].casefold() == labels[1].casefold():
        return None
    counts = []
    for name in labels:
        match = re.search(
            rf"(?<![\w-]){re.escape(name)}\s+(?:takes|uses|requires|cần|dùng)\s+{_AMOUNT}",
            question, re.I,
        )
        if not match:
            return None
        counts.append((Decimal(match[1]), _EXPONENTS[match[2].casefold()]))
    if counts[1][0] == 0 or counts[0][1] != counts[1][1]:
        return None
    figure = figures.pop()
    threshold = thresholds.pop()
    caption_pattern = re.compile(rf"^(?:Figure|Fig\.?)\s+{re.escape(figure)}\s*[:.]", re.I)
    summary_pattern = re.compile(
        rf"(?<![\w-]){re.escape(labels[1])}\s+(?:needs|uses|takes)\s+(\d+) times fewer steps than "
        rf"{re.escape(labels[0])}(?![\w-])", re.I,
    )
    candidates = []
    with pymupdf.open(pdf_path) as document:
        for page in document:
            blocks = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
            for block in blocks:
                lines = [_superscript_text(line).strip() for line in block.get("lines", [])]
                if not lines or not caption_pattern.match(lines[0]) or threshold not in " ".join(lines):
                    continue
                caption = pymupdf.Rect(block["bbox"])
                for prior in blocks:
                    box = pymupdf.Rect(prior["bbox"])
                    if not (0 <= caption.y0 - box.y1 <= 22 and abs(caption.x0 - box.x0) <= 15):
                        continue
                    rows = [_superscript_text(line).strip() for line in prior.get("lines", [])]
                    if not any(re.fullmatch(rf"Steps to\s+{re.escape(threshold)}", line, re.I) for line in rows):
                        continue
                    if _figure_counts_match(rows, labels, counts):
                        n = page.number + 1
                        source = {"page": n, "bbox": list(box | caption), "label": "Số bước trong hình"}
                        notes = []
                        for item in page.get_text("blocks", flags=pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES):
                            prose = " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", item[4]).split())
                            if summary := summary_pattern.search(prose):
                                notes.append((summary[1], {"page": n, "bbox": list(item[:4]), "label": "Tóm tắt trong bài"}))
                        candidates.append((source, notes))
    if len(candidates) != 1:
        return None
    source, notes = candidates[0]
    value = counts[0][0] / counts[1][0]
    answer = f"Tỷ lệ {labels[0]}/{labels[1]} = {counts[0][0]} / {counts[1][0]} ≈ {value:.2f} lần từ số bước ghi trong hình."
    if len(notes) == 1:
        count, note = notes[0]
        answer += f" Phần mô tả của bài báo tóm tắt mức tiết kiệm là {count} lần."
        source = {**source, "regions": [source, note]}
    return f"{answer} [Trang {source['page']}]", source


def _figure_counts_match(rows, labels, counts):
    for label, (amount, exponent) in zip(labels, counts):
        indices = [i for i, key in enumerate(rows[:-1]) if label.casefold() == key.casefold()]
        if len(indices) != 1 or not (cell := _CELL.fullmatch(rows[indices[0] + 1])):
            return False
        if (Decimal(cell[1]), cell[2]) != (amount, exponent):
            return False
    return True
