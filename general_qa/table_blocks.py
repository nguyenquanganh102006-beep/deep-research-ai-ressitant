"""Recover table bodies stored as one PDF block with vertically aligned values."""

import re

import pymupdf


def aligned_body(page, block):
    rows = {}
    for word in page.get_text("words", clip=pymupdf.Rect(block[:4]) + (-1, -1, 1, 1)):
        if re.fullmatch(r"[+−-]?\d+(?:[.,]\d+)*%?", word[4]):
            rows.setdefault(round(word[3]), []).append(word[2])
    if len(rows) < 3:
        return False
    return any(
        sum(any(abs(x - edge) < 4 for x in row) for row in rows.values()) >= 3
        for values in rows.values()
        for edge in values
    )


def block_table(path, question):
    from src.table_evidence import _EXTENDED_QUESTION_TABLE

    labels = _EXTENDED_QUESTION_TABLE.findall(question)
    if len(labels) != 1:
        return
    caption = re.compile(
        rf"^\s*Table\s+{re.escape(labels[0])}(?:[.:](?!\d)|\s*\n)", re.IGNORECASE
    )
    candidates = []

    def add(page, box):
        box = page.rect & (box + (-2, -2, 2, 2))
        text = page.get_text("text", clip=box, sort=True).strip()
        if len(text) <= 3150:
            candidates.append(
                {
                    "page_start": page.number + 1,
                    "page_end": page.number + 1,
                    "bbox": list(box),
                    "content": text,
                }
            )

    with pymupdf.open(path) as doc:
        for page in doc:
            blocks = [b for b in page.get_text("blocks") if b[6] == 0]
            for h in blocks:
                if not caption.match(h[4]):
                    continue
                if re.search(r"\bcontinued\b", h[4], re.IGNORECASE):
                    return
                if aligned_body(page, h):
                    add(page, pymupdf.Rect(h[:4]))
                    continue
                for sign in (1, -1):
                    box = pymupdf.Rect(h[:4])
                    for b in sorted(blocks, key=lambda b: sign * b[1]):
                        gap = b[1] - box.y1 if sign == 1 else box.y0 - b[3]
                        if b == h or gap < -1 or b[2] < h[0] or b[0] > h[2]:
                            continue
                        if gap > 19 or re.match(
                            r"(?i)^\s*(?:table|figure|algorithm)\s+", b[4]
                        ):
                            break
                        if len(b[4].split()) > 20 and not aligned_body(page, b):
                            break
                        box |= pymupdf.Rect(b[:4])
                        if not aligned_body(page, b):
                            continue
                        add(page, box)
                        break
    if len(candidates) == 1:
        return candidates[0]
