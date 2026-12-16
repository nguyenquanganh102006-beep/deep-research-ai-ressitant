"""Recover a uniquely numbered algorithm between matching PDF horizontal rules."""

import re
import unicodedata

import pymupdf

from .evidence import Region


def bounded_algorithm(path, question):
    ids = re.findall(r"\b(?:algorithm|thuật toán)\s+(\d+)\b", question, re.IGNORECASE)
    if len(ids) != 1 or re.search(
        r"\b(?:table|bảng|figure|hình|appendix|phụ lục|section|mục|equation|phương trình|outside|elsewhere|experiment\w*|thực nghiệm|compare|so sánh|why|tại sao|vì sao)\b|(?:algorithm|thuật toán)\s+\d+\s*(?:,|and|or|và|hoặc|[-–])\s*\d",
        question,
        re.IGNORECASE,
    ):
        return
    heading = re.compile(rf"^\s*Algorithm\s+{ids[0]}(?!\w|\.\d)", re.IGNORECASE)
    with pymupdf.open(path) as doc:
        found = [item for page in doc for item in page_algorithms(page, heading)]
    if len(found) == 1:
        return found[0]


def overlaps_box(target, source):
    """Allow both narrow line citations and larger blocks covering the algorithm."""
    if target.page != source.page:
        return False
    box, citation = pymupdf.Rect(target.box), pymupdf.Rect(source.box)
    area = min(box.get_area(), citation.get_area())
    return area > 0 and (box & citation).get_area() >= area * 0.5


def page_algorithms(page, heading):
    found = []
    headers = [b for b in page.get_text("blocks") if b[6] == 0 and heading.match(b[4])]
    if not headers:
        return []
    rules = sorted(
        (
            d["rect"]
            for d in page.get_drawings()
            if d["rect"].width > 100 and d["rect"].height < 3
        ),
        key=lambda r: r.y0,
    )
    for h in headers:
        for top in rules:
            if not -4 <= h[1] - top.y0 <= 8 or abs(h[0] - top.x0) > 10:
                continue
            below = [
                r
                for r in rules
                if r.y0 > top.y0 + 5
                and abs(r.x0 - top.x0) < 3
                and abs(r.x1 - top.x1) < 3
            ]
            if (
                len(below) < 2
                or below[0].y0 - top.y0 > 55
                or below[1].y0 - below[0].y0 < 24
            ):
                continue
            box = page.rect & pymupdf.Rect(
                top.x0 - 2, top.y0 - 2, top.x1 + 2, below[1].y1 + 2
            )
            text = unicodedata.normalize("NFKC", page.get_text(clip=box)).strip()
            if (
                not heading.match(text)
                or len(text) > 4400
                or not re.search(
                    r"(?im)^\s*(?:\d+\s*:|input\b|for\b|while\b|return\b)", text
                )
            ):
                continue
            if re.search(r"(?im)\n\s*(?:Algorithm\s+\d+|continued\b)", text):
                continue
            found.append(Region(page.number + 1, tuple(box), text, "algorithm"))
            break
    return found
