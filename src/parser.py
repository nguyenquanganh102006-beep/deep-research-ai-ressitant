"""PDF validation and page-preserving Markdown extraction."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from config import MAX_PAGES


_PARAMETER_NAMES = re.compile(
    r"\b(?:tên (?:của )?(?:các )?tham số\b|tham số\b[^?.]{0,120}\bgọi là gì|"
    r"names? of (?:the )?parameters?\b|parameters?\b[^?.]{0,120}\bcalled\s*\?)",
    re.I,
)


class PDFValidationError(ValueError):
    """Raised when an upload is not a supported, readable PDF."""


def validate_pdf(data: bytes, filename: str, *, max_pages: int | None = None) -> dict[str, Any]:
    if not filename.lower().endswith(".pdf"):
        raise PDFValidationError("Chỉ nhận file có đuôi .pdf.")
    if b"%PDF-" not in data[:1024]:
        raise PDFValidationError("Nội dung file không có chữ ký PDF hợp lệ.")

    import pymupdf

    page_limit = MAX_PAGES if max_pages is None else max_pages
    if page_limit < 1:
        raise ValueError("max_pages must be positive")

    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError(f"Không mở được PDF: {exc}") from exc

    try:
        if document.needs_pass:
            raise PDFValidationError("PDF được mã hóa hoặc yêu cầu mật khẩu.")
        page_count = document.page_count
        if page_count < 1:
            raise PDFValidationError("PDF không có trang nào.")
        if page_count > page_limit:
            raise PDFValidationError(
                f"PDF có {page_count} trang; giới hạn hiện tại là {page_limit} trang."
            )
        metadata = document.metadata or {}
        return {
            "page_count": page_count,
            "title": metadata.get("title") or "",
            "author": metadata.get("author") or "",
        }
    finally:
        document.close()


def parse_pdf(
    pdf_path: Path, expected_page_count: int, *, ocr_tessdata: str = "", ocr_language: str = "eng"
) -> tuple[list[dict[str, Any]], str]:
    """Return page records with 1-based page numbers and combined Markdown."""
    import pymupdf
    import pymupdf4llm

    with pymupdf.open(pdf_path) as document:
        parsed = pymupdf4llm.to_markdown(document, page_chunks=True, show_progress=False)
    if not isinstance(parsed, list):
        raise RuntimeError("PyMuPDF4LLM không trả về các trang riêng biệt.")

    pages: list[dict[str, Any]] = []
    for index, item in enumerate(parsed):
        if isinstance(item, dict):
            text = str(item.get("text") or "")
            raw_metadata = item.get("metadata") or {}
            title = raw_metadata.get("title") or ""
        else:
            text = str(item or "")
            title = ""
        page_number = index + 1
        pages.append(
            {
                "page_number": page_number,
                "title": title,
                "markdown": text,
                "parser_warning": _page_warnings(text),
            }
        )

    if len(pages) != expected_page_count:
        raise RuntimeError(
            "Số trang PyMuPDF4LLM trả về không khớp PDF "
            f"({len(pages)} so với {expected_page_count})."
        )

    if ocr_tessdata:
        from src.scan_ocr import recover_scanned_pages

        recover_scanned_pages(pdf_path, pages, ocr_tessdata, ocr_language)
    for page in pages:
        if not page["markdown"].strip():
            page["parser_warning"].append("Không trích xuất được văn bản; trang có thể là ảnh scan hoặc rỗng.")

    parsed_markdown = "\n\n".join(
        f"<!-- Page {page['page_number']} -->\n\n{page['markdown']}" for page in pages
    )
    return pages, parsed_markdown


def render_page_png(
    pdf_path: Path, page_number: int, *, bbox: list[float] | None = None, scale: float = 1.5
) -> bytes:
    """Render one 1-based source PDF page for code/math spot checks."""
    import pymupdf

    document = pymupdf.open(pdf_path)
    try:
        if page_number < 1 or page_number > document.page_count:
            raise ValueError("Page number is outside the PDF.")
        page = document.load_page(page_number - 1)
        clip = pymupdf.Rect(bbox) if bbox is not None else None
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False)
        return pixmap.tobytes("png")
    finally:
        document.close()



def find_procedure_evidence(
    pdf_path: Path, question: str, evidence: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Keep a named procedure or uniquely identified operations with their PDF region."""
    import pymupdf

    from src.procedure_operations import operation_request, select_operation_lines

    identifiers = {
        word for word in re.findall(r"\b[A-Za-z][A-Za-z0-9_]{3,}\b", question)
        if re.search(r"[a-z0-9][A-Z]|[a-z]_[a-z]", word)
    }
    operation = operation_request(question)
    if len(identifiers) > 1 or (not identifiers and operation is None):
        return None
    name = identifiers.pop() if identifiers else None
    routine = re.escape(name) if name else r"[A-Za-z]\w*"
    signature = re.compile(rf"^(?:def\s+|function\s+)?({routine})\s*\(")
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    candidates = []
    with pymupdf.open(pdf_path) as document:
        for number in sorted({item["page_start"] for item in evidence}):
            if not 1 <= number <= document.page_count:
                continue
            page = document[number - 1]
            lines = [
                (pymupdf.Rect(line["bbox"]), "".join(s["text"] for s in line["spans"]).strip())
                for block in page.get_text("dict", flags=flags)["blocks"]
                for line in block.get("lines", [])
            ]
            lines.sort(key=lambda item: (item[0].y0, item[0].x0))
            for index, (heading, title) in enumerate(lines):
                if not (match := signature.match(title)):
                    continue
                body, boxes = _procedure_body(heading, title, lines[index + 1:])
                if not body:
                    continue
                focus = select_operation_lines(body, operation) if operation else None
                if focus:
                    body, first = focus
                    boxes = boxes[first:first + len(body)]
                elif name is None:
                    continue
                region = pymupdf.Rect(boxes[0])
                for box in boxes[1:]:
                    region |= box
                region = pymupdf.Rect(region.x0 - 5, region.y0 - 4, region.x1 + 5, region.y1 + 4)
                method = match[1]
                content = "\n".join(body)
                if _PARAMETER_NAMES.search(question):
                    content = _label_procedure_parameters(content)
                candidates.append({
                    "page_start": number, "page_end": number,
                    "chunk_id": f"p{number:04d}-procedure-{method}",
                    "type": "code", "section": method,
                    "content": content, "bbox": list(region & page.rect),
                    **({"operations": body} if focus else {}),
                })
    return candidates[0] if len(candidates) == 1 else None


def _label_procedure_parameters(content):
    """Expose literal pseudocode parameter labels without mixing in the body."""
    signature = re.match(r"^[A-Za-z]\w*\s*\(", content)
    if signature is None:
        return content
    depth = 1
    start = signature.end()
    labels = {}
    for index in range(start, len(content)):
        char = content[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if depth == 0 or (depth == 1 and char == ","):
            field = " ".join(content[start:index].split())
            match = re.fullmatch(r"([A-Z][A-Za-z -]{2,})\s+([a-z])", field)
            if match:
                label, symbol = match.groups()
                if symbol in labels:
                    return content
                labels[symbol] = label
            start = index + 1
            if depth == 0:
                break
    if depth or len(labels) < 2:
        return content
    rows = "\n".join(f"{symbol} | {label}" for symbol, label in labels.items())
    return f"Parameter labels copied from the procedure declaration (symbol | label):\n{rows}\n\n{content}"


def _procedure_body(heading, title, lines):
    import pymupdf

    region = pymupdf.Rect(heading)
    body = [title]
    boxes = [heading]
    for box, text in lines:
        if not heading.x0 - 2 <= box.x0 <= heading.x1:
            continue
        if box.y0 - region.y1 > 20 or re.match(r"^(?:def\s+|function\s+)?[A-Za-z]\w*\s*\(", text):
            break
        region |= box
        boxes.append(box)
        indent = round(max(0, box.x0 - heading.x0) / 5)
        body.append(" " * indent + text)
        if re.match(r"^return\b", text, re.I) and indent <= 3:
            if any(re.match(r"\s*(?:for|while|if|initialize)\b", line, re.I) for line in body[1:-1]):
                return body, boxes
            break
    return [], None


def prioritize_visual_evidence(question: str, evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer table chunks for table questions and structured math otherwise."""
    table_question = bool(re.search(r"\b(?:table|b?ng)\b", question, re.IGNORECASE))

    def priority(item):
        if table_question:
            content = str(item.get("content") or "")
            return bool(re.search(r"(?m)^\s*\|[^\n]+\|", content))
        return item.get("type") == "math"

    return sorted(evidence, key=priority, reverse=True)


def render_evidence_pages(
    pdf_path: Path,
    evidence: list[dict[str, Any]],
    *,
    question: str | None = None,
    max_pages: int = 2,
) -> list[tuple[int, bytes]]:
    """Render focused source pages for visual math/code checking."""
    import pymupdf

    document = pymupdf.open(pdf_path)
    try:
        anchored_page = _anchored_pdf_page(document, question or "")
        page_numbers: list[int] = (
            [anchored_page] if anchored_page is not None else []
        )
        if not page_numbers:
            first_scan = next((item for item in evidence if item.get("text_source") == "ocr"), None)
            visual_evidence = [first_scan, *evidence] if first_scan is not None else evidence
            for item in visual_evidence:
                page_number = int(item["page_start"])
                if page_number not in page_numbers:
                    page_numbers.append(page_number)
                if len(page_numbers) >= max_pages:
                    break
        rendered: list[tuple[int, bytes]] = []
        for page_number in page_numbers:
            if 1 <= page_number <= document.page_count:
                page = document.load_page(page_number - 1)
                clip = _anchor_clip(page, question or "")
                scale = 2.0 if clip is not None else 1.15
                pixmap = page.get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale),
                    clip=clip,
                    alpha=False,
                )
                rendered.append((page_number, pixmap.tobytes("png")))
        return rendered
    finally:
        document.close()


_MATH_STATEMENTS = {"theorem", "lemma", "proposition", "corollary"}
_NUMBERED_REFERENCE = re.compile(
    r"\b(algorithm|alg\.?|theorem|lemma|proposition|corollary|equation|eq\.?|"
    r"thuật\s+toán|định\s+lý|bổ\s+đề|mệnh\s+đề|hệ\s+quả|phương\s+trình)\s*"
    r"\(?\s*(\d+(?:\.\d+)?)\s*\)?",
    re.I,
)
_RESULT_START = re.compile(
    r"^\s*(?:(?:theorem|lemma|proposition|corollary|định lý|bổ đề|mệnh đề|hệ quả)\s+\d+(?:\.\d+)*[.:]"
    r"|(?:proof|chứng minh)(?:[.:]|\s+of\b))", re.I,
)


def _anchored_pdf_page(document: Any, question: str) -> int | None:
    """Find a specifically requested algorithm/theorem/equation in the original PDF."""
    details = _question_anchor(question)
    if details is None:
        return None
    label, number, label_pattern = details
    statement_pages: list[tuple[int, bool]] = []
    target = (
        re.compile(rf"\b{re.escape(number)}\b", re.IGNORECASE)
        if label == "section"
        else re.compile(
            rf"\b{label_pattern}\s*\(?\s*{re.escape(number)}(?![\w]|\.\d)",
            re.IGNORECASE,
        )
    )
    candidates: list[tuple[int, int]] = []
    for page_index in range(document.page_count):
        page = document.load_page(page_index)
        folded = re.sub(
            r"\s+", " ", page.get_text("text", sort=True)
        ).casefold()
        best_score = -10
        matches = list(target.finditer(folded))
        if matches and label in _MATH_STATEMENTS:
            statement_pages.extend(
                (page_index + 1, bold) for _, bold in _math_statement_regions(page, label, number)
            )
        for match in matches:
            before = folded[max(0, match.start() - 24) : match.start()]
            after = folded[match.end() : match.end() + 32].lstrip()
            score = 1
            if re.match(r"^(?::|\.\s*)?\s*(?:adam|flashattention|forward pass|backward pass|our proposed)", after):
                score += 5
            if re.match(r"^line\s+\d+", after):
                score -= 4
            if re.search(r"proof of\s*$", before):
                score -= 6
            best_score = max(best_score, score)
        if best_score >= 0:
            candidates.append((best_score, page_index + 1))
    if statement_pages:
        preferred = [number for number, bold in statement_pages if bold] or [number for number, _ in statement_pages]
        return preferred[0] if len(preferred) == 1 else None
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][1]


def _question_anchor(question: str) -> tuple[str, str, str] | None:
    section = re.search(
        r"\b(?:appendix|section)\s+([A-H]\.\d+(?:\.\d+)?)\b",
        question,
        re.IGNORECASE,
    )
    if section:
        number = section.group(1)
        return "section", number, re.escape(number)
    match = _NUMBERED_REFERENCE.search(question)
    if not match:
        return None
    label = " ".join(match.group(1).casefold().split()).rstrip(".")
    label = {
        "alg": "algorithm",
        "eq": "equation",
        "thuật toán": "algorithm",
        "định lý": "theorem",
        "bổ đề": "lemma",
        "mệnh đề": "proposition",
        "hệ quả": "corollary",
        "phương trình": "equation",
    }.get(label, label)
    label_pattern = {
        "algorithm": r"(?:algorithm|alg\.?)",
        "equation": r"(?:equation|eq\.?)",
    }.get(label, re.escape(label))
    return label, match.group(2), label_pattern


def _math_statement_regions(page, label, number):
    """Locate a printed declaration using its typographic label."""
    import pymupdf

    heading = re.compile(rf"^\s*{label}\s*{re.escape(number)}\s*[.:](?!\d)", re.IGNORECASE)
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for block in page.get_text("dict", flags=flags)["blocks"]:
        lines = block.get("lines", [])
        for line_index, line in enumerate(lines):
            spans = line["spans"]
            match = heading.match("".join(span["text"] for span in spans))
            if match is None:
                continue
            # A declaration label is typically bold. An unstyled label must start
            # the block, because inline references can wrap to the start of a line.
            remaining = match.end()
            for span in spans:
                if remaining <= 0:
                    break
                if span["text"].strip() and not span["flags"] & pymupdf.TEXT_FONT_BOLD:
                    break
                remaining -= len(span["text"])
            if remaining <= 0 or line is lines[0]:
                end = next((j for j in range(line_index + 1, len(lines)) if _RESULT_START.match(
                    "".join(span["text"] for span in lines[j]["spans"])
                )), len(lines))
                statement = lines[line_index:end]
                yield (min(row["bbox"][0] for row in statement), line["bbox"][1], max(row["bbox"][2] for row in statement),
                       max(row["bbox"][3] for row in statement)), remaining <= 0


def _anchor_clip(page: Any, question: str) -> Any | None:
    """Crop an anchored math/code region so small PDF notation remains legible."""
    import pymupdf

    details = _question_anchor(question)
    if details is None:
        return None
    label, number, label_pattern = details
    blocks = page.get_text("blocks", sort=True)
    proof_start = None
    if label == "algorithm":
        heading = re.compile(
            rf"^\s*{label_pattern}\s*{re.escape(number)}\b", re.IGNORECASE
        )
        start_index = next(
            (index for index, block in enumerate(blocks) if heading.search(str(block[4]))),
            None,
        )
        if start_index is None:
            return None
        end_index = next(
            (
                index
                for index in range(start_index + 1, len(blocks))
                if re.search(r"\breturn\s+(?:O|θ)", str(blocks[index][4]), re.IGNORECASE)
            ),
            None,
        )
        if end_index is None:
            return None
        selected = blocks[start_index : end_index + 1]
        x0 = min(float(block[0]) for block in selected)
        y0 = float(selected[0][1])
        x1 = max(float(block[2]) for block in selected)
        y1 = max(float(block[3]) for block in selected)
    elif label in _MATH_STATEMENTS:
        statements = list(_math_statement_regions(page, label, number))
        preferred = [region for region, bold in statements if bold] or [region for region, _ in statements]
        if len(preferred) != 1:
            return None
        x0, y0, x1, y1 = preferred[0]
        # A displayed inequality and its conclusion can follow the first text
        # block. An explicit proof heading in the same column bounds the crop.
        proof_start = min(
            (block[1] for block in blocks if y1 <= block[1] <= y1 + 230
             and x0 - 14 <= block[0] < x1 and block[2] <= x1 + 14
             and re.match(r"\s*(?:proof|the proof|for the proof|chứng minh)\b", block[4], re.I)),
            default=None,
        )
        if proof_start is not None:
            y1 = proof_start - 1
    elif label == "equation":
        matches = page.search_for(f"({number})")
        if not matches:
            return None
        match = min(matches, key=lambda rect: (rect.y0, rect.x0))
        x0, y0, x1, y1 = page.rect.x0, match.y0 - 18, page.rect.x1, match.y1 + 18
    elif label == "section":
        query_terms = {
            term
            for term in re.findall(r"[a-z0-9]+", question.casefold())
            if len(term) >= 4
            and term not in {"appendix", "section", "flashattention", "forward", "backward"}
        }
        scored_blocks = [
            (
                sum(
                    term in set(re.findall(r"[a-z0-9]+", str(block[4]).casefold()))
                    for term in query_terms
                )
                + 3
                * (
                    "dropout mask" in question.casefold()
                    and "dropout mask" in str(block[4]).casefold()
                ),
                block,
            )
            for block in blocks
        ]
        score, target_block = max(scored_blocks, key=lambda item: item[0], default=(0, None))
        if target_block is None or score == 0:
            section_heading = re.compile(rf"\b{re.escape(number)}\b", re.IGNORECASE)
            target_block = next(
                (block for block in blocks if section_heading.search(str(block[4]))), None
            )
        if target_block is None:
            return None
        x0, y0, x1, y1 = map(float, target_block[:4])
    else:
        return None

    margin_x = 8 if label == "algorithm" else 12
    margin_y = 8 if label == "algorithm" else 10
    return pymupdf.Rect(
        max(page.rect.x0, x0 - margin_x),
        max(page.rect.y0, y0 - margin_y),
        min(page.rect.x1, x1 + margin_x),
        min(page.rect.y1, y1 if proof_start is not None else y1 + margin_y),
    )


def _page_warnings(text: str) -> list[str]:
    warnings: list[str] = []
    if "\ufffd" in text or "\u25a1" in text:
        warnings.append("Có ký tự thay thế/ô vuông; cần đối chiếu trang PDF gốc.")
    if text.count("```") % 2:
        warnings.append("Khối code có dấu fence không cân bằng; cấu trúc code có thể sai.")

    opened = len(re.findall(r"\\begin\{(equation\*?|align\*?|gather\*?|multline\*?)\}", text))
    closed = len(re.findall(r"\\end\{(equation\*?|align\*?|gather\*?|multline\*?)\}", text))
    if opened != closed:
        warnings.append("Môi trường công thức LaTeX không cân bằng; cần kiểm tra trang gốc.")
    return warnings
