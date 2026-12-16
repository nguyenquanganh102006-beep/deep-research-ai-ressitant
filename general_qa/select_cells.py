"""High precision table comparisons from source labels in either orientation."""

import re
import unicodedata

from .grid import calculate


def terms(text):
    return re.findall(
        r"[^\W_]+(?:[-.][^\W_]+)*", unicodedata.normalize("NFKC", text).casefold()
    )


def best(query, labels):
    words = terms(query)
    # Only accept contiguous labels. A shorter label inside a longer one
    # describes the same mention, while independent mentions are ambiguous.
    spans = []
    for label in set(labels):
        tokens = terms(label)
        if not tokens:
            continue
        for i in range(len(words) - len(tokens) + 1):
            end = i + len(tokens)
            if words[i:end] == tokens:
                spans.append((i, end, label))
    winners = {
        label
        for i, j, label in spans
        if not any(a <= i and j <= b and b - a > j - i for a, b, _ in spans)
    }
    return next(iter(winners)) if len(winners) == 1 else None


def compare(question, cells):
    q = question.casefold()
    if re.search(
        r"\b(?:relative|tương đối|tỷ lệ|ratio|và|and|second value|thứ hai|đúng|true)\b",
        q,
    ):
        return
    change = re.search(r"\b(?:tăng|giảm|increase|decrease|gain|drop)\w*\b", q)
    interval = re.search(r"\b(?:từ|from) (.+?) (?:đến|tới|to) (.+)", q)
    versus = re.search(
        r"(.+?)\b(cao hơn|thấp hơn|higher than|lower than|so với|compared (?:to|with)) (.+)",
        q,
    )
    if interval and change:
        a, b = interval[2], interval[1]
    elif versus and (
        change or versus[2] in ("cao hơn", "thấp hơn", "higher than", "lower than")
    ):
        a, b = versus[1], versus[3]
    else:
        return
    if re.search(r"\b(?:thấp hơn|lower than|giảm|decrease|drop)\w*\b", q):
        a, b = b, a
    options = []
    for fixed, axis in (("column", "row"), ("row", "column")):
        label = best(q, [getattr(c, fixed) for c in cells])
        if not label or not set(terms(label)) <= set(terms(q)):
            continue
        candidates = [c for c in cells if getattr(c, fixed) == label]
        labels = [getattr(c, axis) for c in candidates]
        if len(labels) != len(set(labels)):
            continue
        pair = [best(part, labels) for part in (a, b)]
        if None in pair or pair[0] == pair[1]:
            continue
        selected = [candidates[labels.index(v)] for v in pair]
        try:
            value, unit = calculate(cells, "difference", [c.key for c in selected])
        except ValueError:
            continue
        options.append((selected, value, unit))
    if len(options) == 1:
        return options[0]


def exact_points(question, cells):
    """Only resolve fully bound requests with explicit percent operands."""
    q = re.sub(r"\s+", " ", question.strip())
    match = re.fullmatch(
        r"(?:in table (?:\d+|[ivxlcdm]+),? )?(?:by )?how many percentage points does (.+?) exceed (.+?) in (.+?)\??",
        q,
        re.IGNORECASE,
    )
    if not match:
        match = re.fullmatch(
            r"(?:(?:trong |ở )?bảng (?:\d+|[ivxlcdm]+),? )?(.+?) cao hơn (.+?) bao nhiêu điểm phần trăm (?:về|ở) (.+?)\??",
            q,
            re.IGNORECASE,
        )
    if not match:
        return

    def norm(s):
        return " ".join(unicodedata.normalize("NFKC", s).casefold().split())

    left, right, metric = map(norm, match.groups())
    choices = []
    for axis, fixed in (("row", "column"), ("column", "row")):
        pairs = [
            [
                c
                for c in cells
                if norm(getattr(c, axis)) == name and norm(getattr(c, fixed)) == metric
            ]
            for name in (left, right)
        ]
        if any(len(pair) != 1 for pair in pairs):
            continue
        selected = [pair[0] for pair in pairs]
        try:
            value, unit = calculate(cells, "difference", [c.key for c in selected])
        except ValueError:
            continue
        if unit == "percentage points":
            choices.append((selected, value, unit))
    if len(choices) == 1:
        return choices[0]
