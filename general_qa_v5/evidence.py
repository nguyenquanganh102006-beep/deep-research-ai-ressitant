"""Collect grounded, addressable PDF excerpts without benchmark metadata."""

import re
import unicodedata
from dataclasses import dataclass

import pymupdf

from .grid import grid
from .procedure import analyze
from .select_cells import compare, terms


@dataclass(frozen=True)
class Region:
    page: int
    box: tuple
    text: str
    kind: str
    single_page: bool = True

    def source(self):
        return {
            "page": self.page,
            "bbox": list(self.box),
            "quote": self.text,
            "label": self.kind,
        }


def statement_context(page, block):
    words = page.get_text("words", clip=block)
    groups = {}
    for w in words:
        groups.setdefault(w[5:7], []).append(w)
    lines = []
    for row in groups.values():
        raw = " ".join(w[4] for w in row)
        lines.append(" " * min(40, max(0, round((row[0][0] - block.x0) / 4))) + raw)
    steps = analyze(lines)
    if sum(s.kind != "statement" for s in steps) < 2:
        return None
    return "\n".join(s.text for s in steps)


def collect(path, question, matches, extra=""):
    from src.table_evidence import find_table_evidence

    result = []
    table = find_table_evidence(
        path, question, matches, search_pdf=True, roman_labels=True
    )
    pages = list(dict.fromkeys(m["page_start"] for m in matches))
    query = set(terms(question + " " + extra))
    anchor = re.search(r"\b(?:algorithm|thuật toán)\s+(\d+)\b", question, re.IGNORECASE)
    with pymupdf.open(path) as pdf:
        parts = (table.get("parts") or [table]) if table else []
        for part in parts:
            n = part["page_start"]
            page = pdf[n - 1]
            box = page.rect & pymupdf.Rect(part["bbox"])
            if not box.is_empty:
                result.append(
                    Region(
                        n,
                        tuple(box),
                        part["content"][:3200],
                        "table",
                        len(parts) == 1 and part["page_end"] == n,
                    )
                )
                if len(parts) == 1 and part.get("body_bbox") and part["page_end"] == n:
                    cells = grid(page, page.rect & pymupdf.Rect(part["body_bbox"]))
                    hit = compare(question, cells)
                    if hit:
                        selected, value, unit = hit
                        for c in selected:
                            result.append(
                                Region(
                                    n, c.box, f"{c.row} | {c.column} = {c.raw}", "cell"
                                )
                            )
                        result.append(
                            Region(
                                n,
                                tuple(box),
                                f"Checked difference of the preceding two cells: {value} {unit}",
                                "calculation",
                            )
                        )
        candidates = []
        for page in pdf:
            n = page.number + 1
            if not (extra or anchor or n in pages):
                continue
            blocks = page.get_text("blocks")
            for i, b in enumerate(blocks):
                body = unicodedata.normalize("NFKC", b[4]).strip()
                if b[6] != 0 or len(body) < 8:
                    continue
                explicit = anchor and re.search(
                    rf"^algorithm\s+{anchor[1]}\b", body, re.IGNORECASE
                )
                overlap = {t for t in terms(body) if t in query and len(t) > 2}
                if not (overlap or explicit or n in pages):
                    continue
                rank = (
                    len(overlap)
                    + (3 / (1 + pages.index(n)) if n in pages else 0)
                    + (25 if explicit else 0)
                )
                signatures = re.findall(
                    r"(?mi)^\s*(?:(?:function|def|procedure)\s+)?([a-z_]\w{2,})\s*\(",
                    body,
                )
                if any(name.casefold() in query for name in signatures):
                    rank += 36
                if re.search(r"(?im)^algorithm\s+\d+", body):
                    rank += 4
                if explicit or re.match(r"(?:def |function )?\w+\s*\(", body):
                    rank += 2
                candidates.append((rank, n, i, blocks, bool(explicit)))
        for _, n, i, blocks, explicit in sorted(candidates, key=lambda x: -x[0]):
            if len(result) >= 9:
                break
            page = pdf[n - 1]
            b = blocks[i]
            rect = page.rect & pymupdf.Rect(b[:4])
            if rect.is_empty or any(
                r.page == n
                and (pymupdf.Rect(r.box) & rect).get_area() > rect.get_area() * 0.6
                for r in result
            ):
                continue
            parts = [b[4]]
            procedure_start = re.compile(
                r"^(?:def |function |procedure )?[A-Za-z_]\w{2,}\s*\("
            )
            signature = any(procedure_start.match(line) for line in b[4].splitlines())
            for following in blocks[i + 1 : i + 14]:
                if (
                    sum(map(len, parts)) > 1050
                    or following[6] != 0
                    or following[1] < rect.y0 - 3
                    or following[1] > rect.y1 + 30
                ):
                    break
                if (
                    signature
                    and procedure_start.match(following[4])
                    and following[0] <= rect.x0 + 4
                ):
                    break
                if following[0] > rect.x1 + 30 or following[2] < rect.x0 - 30:
                    break
                rect |= pymupdf.Rect(following[:4])
                parts.append(following[4])
            rect &= page.rect
            code = statement_context(page, rect)
            text = code or "\n".join(parts)
            result.append(
                Region(
                    n,
                    tuple(rect),
                    unicodedata.normalize("NFKC", text[:1450]),
                    "algorithm" if code or explicit else "passage",
                )
            )
    return result
