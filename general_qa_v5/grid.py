"""Local, source-addressable numeric cells for PDF table questions."""

import re
from dataclasses import dataclass
from decimal import Decimal
from statistics import median

import pymupdf

NUMBER = re.compile(r"([+−-]?\d{1,16}(?:\.\d{1,12})?)(%?)[†*]?")


@dataclass(frozen=True)
class Cell:
    key: str
    page: int
    box: tuple
    row: str
    column: str
    raw: str

    def number(self):
        match = NUMBER.fullmatch(self.raw)
        if not match:
            raise ValueError("missing or ambiguous cell")
        return Decimal(match[1].replace("−", "-")), match[2]


def center(word):
    return (word[0] + word[2]) / 2


def grid(page, box):
    region = pymupdf.Rect(box)
    if region.is_empty or not page.rect.contains(region):
        raise ValueError("invalid table region")
    words = page.get_text("words", clip=region)
    if not words:
        return []
    tolerance = max(1, median(w[3] - w[1] for w in words) * 0.4)
    lines = []
    for w in sorted(words, key=lambda w: w[3]):
        if not lines or w[3] - lines[-1][0][3] > tolerance:
            lines.append([])
        lines[-1].append(w)
    for line in lines:
        line.sort(key=center)
    # Infer anchors from repeated numbers in different rows.
    clusters = []
    for x, i in sorted(
        (center(w), i)
        for i, line in enumerate(lines)
        for w in line
        if NUMBER.fullmatch(w[4])
    ):
        if not clusters or x - median(clusters[-1][0]) > 2 * tolerance:
            clusters.append(([], set()))
        clusters[-1][0].append(x)
        clusters[-1][1].add(i)
    anchors = [median(xs) for xs, indices in clusters if len(indices) >= 2]
    if not anchors:
        return []

    def nearest(w):
        return min(range(len(anchors)), key=lambda j: abs(center(w) - anchors[j]))

    headers = [[] for _ in anchors]
    group = ""
    cells = []
    for i, line in enumerate(lines):
        aligned = [[] for _ in anchors]
        for w in line:
            j = nearest(w)
            if abs(center(w) - anchors[j]) <= 2 * tolerance and (
                NUMBER.fullmatch(w[4]) or w[4] in ("—", "–", "-")
            ):
                aligned[j].append(w)
        if not any(aligned):
            if line[-1][2] < anchors[0] - tolerance:
                group = " ".join(w[4] for w in line)
            elif not cells:
                for w in line:
                    if w[2] >= anchors[0] - 3 * tolerance:
                        headers[nearest(w)].append(w[4])
            continue
        label = " ".join(
            w[4] for w in line if w[2] < anchors[0] - tolerance and w not in aligned[0]
        )
        row = " ".join(filter(None, (group, label)))
        for j, items in enumerate(aligned):
            if len(items) != 1 or not row or not headers[j]:
                continue
            word = items[0]
            n = page.number + 1
            cells.append(
                Cell(
                    f"p{n}r{i}c{j}",
                    n,
                    tuple(word[:4]),
                    row,
                    " ".join(headers[j]),
                    word[4],
                )
            )
    return cells


def calculate(cells, operation, keys):
    """Resolve supplied cell references locally. No numeric literals from the model."""
    index = {c.key: c for c in cells}
    if (
        len(index) != len(cells)
        or not keys
        or len(set(keys)) != len(keys)
        or any(k not in index for k in keys)
    ):
        raise ValueError("invalid references")
    selected = [index[k] for k in keys]
    if operation == "lookup" and len(selected) == 1:
        return selected[0].number()
    if operation in ("rank_ascending", "rank_descending"):
        if (
            len(selected) < 2
            or len({c.column for c in selected}) != 1
            or len({c.row for c in selected}) != len(selected)
        ):
            raise ValueError("ambiguous ranking")
        numbers = [c.number() for c in selected]
        if len({u for _, u in numbers}) != 1:
            raise ValueError("incompatible units")
        ordered = sorted(
            {v for v, _ in numbers}, reverse=operation == "rank_descending"
        )
        return [
            (v, [c.key for c, (x, _) in zip(selected, numbers) if x == v])
            for v in ordered
        ], numbers[0][1]
    if len(selected) != 2:
        raise ValueError("expected two operands")
    left, right = selected
    if left.column != right.column and left.row != right.row:
        raise ValueError("different row and column")
    a, u = left.number()
    b, v = right.number()
    if u != v:
        raise ValueError("incompatible units")
    if operation == "difference":
        return a - b, "percentage points" if u == "%" else ""
    if operation == "ratio" and b:
        return a / b, ""
    if operation == "relative_change" and b > 0:
        return (a - b) * 100 / b, "%"
    raise ValueError("invalid operation or denominator")
