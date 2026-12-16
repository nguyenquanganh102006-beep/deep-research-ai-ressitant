"""Collect grounded, addressable PDF excerpts without benchmark metadata."""

import os
import re
import unicodedata
from dataclasses import dataclass

import pymupdf

from .grid import grid
from .procedure import analyze
from .select_cells import compare, exact_points, terms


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


def caption_context(path, question):
    """Locate numbered captions even when retrieval missed the page."""
    table = re.search(r"\b(?:table|bảng)\s+(?:\d+|[IVX]+)\b", question, re.I)
    if table and not re.search(
        r"so sánh (?:những )?gì|(?:trình bày|mô tả|thể hiện|tóm tắt) (?:điều |những )?gì|"
        r"nội dung|what does .* (?:compare|show|summarize|report)|summarize table", question, re.I
    ):
        return []
    algorithm = re.search(r"\b(?:algorithm|thuật toán)\s+\d+", question, re.I)
    if algorithm and not re.search(r"nhiệm vụ|mục (?:đích|tiêu)|dùng để làm gì|purpose of|what does algorithm", question, re.I):
        return []
    prefix = (r"(?:table|bảng)" if table else r"(?:algorithm|thuật toán)" if algorithm
              else r"(?:fig(?:ure)?\.?|hình)")
    targets = re.findall(r"\b" + prefix + r"\s*(\d{1,3}[a-z]?|[IVX]+)\b", question, re.I)
    if len(targets) != 1:
        return []
    label = re.compile(r"\b" + prefix + r"\s*" + targets[0] + r"\b(?!\.\d)", re.I)
    fallback = []
    with pymupdf.open(path) as pdf:
        for page in pdf:
            blocks = page.get_text("blocks")
            for block in blocks:
                text = block[4].strip()
                match = next((m for m in label.finditer(text)
                              if (m.start() == 0 or text[m.start()-1] == "\n")
                              and re.match(r"(?:\s*[:.\-–]\s*\S|\s+[A-Z][a-z])", text[m.end():])), None)
                if not match:
                    continue
                found = [Region(page.number+1, tuple(block[:4]), text[match.start():match.start()+1200], "passage")]
                if table:
                    # Some PDFs put the caption below the last row in the same block.
                    direction = -1 if text[:match.start()].strip() else 1
                    idx = blocks.index(block)
                    span = [block]
                    for step in range(1, 10):
                        pos = idx + direction * step
                        if not 0 <= pos < len(blocks):
                            break
                        neighbor = blocks[pos]
                        body = neighbor[4].strip()
                        if (re.search(r"(?im)^\s*(?:table|figure|fig\.)\s+\w+", body)
                                or abs(neighbor[1 if direction == 1 else 3] -
                                       span[-1][3 if direction == 1 else 1]) > 32
                                or not body
                                or len(body.splitlines()[0]) > 125):
                            break
                        span.append(neighbor)
                    ordered = span if direction == 1 else span[::-1]
                    table_text = "\n".join(b[4] for b in ordered).replace(text[match.start():], "").strip()
                    if table_text:
                        rect = pymupdf.Rect(block[:4])
                        for part in span:
                            rect |= pymupdf.Rect(part[:4])
                        found.append(Region(page.number+1, tuple(rect), table_text[:2000], "passage"))
                for other in blocks:
                    if other != block and label.search(other[4]):
                        found.append(Region(page.number+1, tuple(other[:4]), other[4][:1400], "passage"))
                        break
                if re.match(r"\s*[:.\-–]", text[match.end():]):
                    return found
                if not fallback:
                    fallback = found
    return fallback


def collect(path, question, matches, extra=""):
    from src.table_evidence import find_table_evidence

    result = caption_context(path, question)
    if result and re.search(r"\b(?:table|bảng)\s+|what does (?:figure|fig\.?) \d+ illustrate|hình \d+ (?:mô tả|minh họa)", question, re.I):
        return result
    # Bibliographic questions need the title block, often absent from ranked chunks.
    if re.search(
        r"\b(?:(?:tiêu đề|tên(?: đầy đủ)?) (?:của )?(?:bài|paper|tài liệu)|"
        r"tác giả (?:đầu tiên|thứ nhất|chính|là ai|của bài)|ai (?:là tác giả|đã viết bài)|"
        r"(?:first|lead) author|who (?:wrote|authored)|(?:paper|article) title|"
        r"title of (?:the |this )?(?:paper|article)|who (?:is|are) the authors?)\b",
        question, re.I,
    ):
        with pymupdf.open(path) as pdf:
            page = pdf[0]
            box = page.rect
            box.y1 = box.y0 + box.height * 0.48
            header = page.get_text(clip=box).strip()
            if len(header) >= 20:
                result.append(Region(1, tuple(box), unicodedata.normalize("NFC", header.replace("ﬂ", "fl").replace("ﬁ", "fi"))[:1450], "passage"))
    table = find_table_evidence(
        path, question, matches, search_pdf=True, roman_labels=True
    )
    if not table and os.getenv("DEEPRESEARCH_TABLE_BLOCKS") == "1":
        from .table_blocks import block_table

        table = block_table(path, question)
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
                    exact = exact_points(question, cells)
                    hit = exact or compare(question, cells)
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
                                f"{value} {unit}"
                                if exact
                                else f"Checked difference of the preceding two cells: {value} {unit}",
                                "exact_points" if exact else "calculation",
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
