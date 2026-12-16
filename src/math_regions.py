"""Geometric candidates for typeset fractions in a searchable PDF."""

import re

import pymupdf


def candidates(doc, q):
    label = re.search(r"\b(?:eq\.?|equation)\s*\((\d+)\)", q, re.IGNORECASE)
    terms = set(re.findall(r"[a-z]{4,}", q.lower()))
    for page in doc:
        words = page.get_text("words")
        lines = [
            d["rect"]
            for d in page.get_drawings()
            if d["rect"].height < 1 and 12 < d["rect"].width < 240
        ]
        for i, w in enumerate(words):
            if w[4] != "=" or i == 0:
                continue
            y = (w[1] + w[3]) / 2
            size = w[3] - w[1]
            bars = [
                b
                for b in lines
                if 0 < b.x0 - w[2] < 6 * size and abs(b.y0 - y) < 0.28 * size
            ]
            if not bars:
                continue
            bar = min(bars, key=lambda b: b.x0)
            group = []
            for v in reversed(words[:i]):
                if (
                    abs((v[1] + v[3]) / 2 - y) > size
                    or v[2] < w[0] - 10 * size
                    or v[2] > w[0] + 2
                ):
                    break
                group.append(v)
            if not group:
                continue
            edge = bar.x1
            for v in words[i + 1 :]:
                if v[0] < edge - 1:
                    continue
                if (
                    abs((v[1] + v[3]) / 2 - y) > size
                    or v[0] - edge > size
                    or re.fullmatch(r"\(\d+\)", v[4])
                ):
                    break
                edge = v[2]
                if v[4].endswith(","):
                    break
            region = (
                group
                + [w]
                + [
                    v
                    for v in words
                    if bar.x0 - 1 <= v[0] < edge
                    and abs((v[1] + v[3]) / 2 - y) < 1.75 * size
                ]
            )
            box = (
                pymupdf.Rect(
                    min(v[0] for v in region) - 4,
                    min(v[1] for v in region) - 1,
                    edge + 4,
                    max(v[3] for v in region) + 2,
                )
                & page.rect
            )
            number = next(
                (
                    v[4]
                    for v in words[i + 1 : i + 35]
                    if re.fullmatch(r"\(\d+\)", v[4])
                    and abs(v[1] - w[1]) < size
                    and v[0] > edge
                ),
                None,
            )
            context = " ".join(v[4] for v in words[max(0, i - 60) : i + 22]).lower()
            score = sum(t in context for t in terms) + 3 * sum(
                t in " ".join(v[4] for v in region).lower() for t in terms
            )
            symbols = set(re.findall(r"\b([a-z])\s*=", q.lower()))
            lhs = " ".join(v[4] for v in group).lower()
            score += 4 * sum(x in lhs for x in symbols)
            if re.search(r"\bformula\b.{0,45}as follows", context):
                score += 2
            if label:
                score += 100 if number == f"({label[1]})" else -100
            yield score, page.number + 1, list(box), number, context
