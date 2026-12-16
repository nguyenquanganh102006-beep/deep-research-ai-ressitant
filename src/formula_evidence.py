"""Locate and preserve printed mathematical evidence in text PDFs."""

import re
import unicodedata
from pathlib import Path

import pymupdf


_EQUALITY_END = r"\b(?!\s*[(+*/^×−-])"
_EQUALITY = re.compile(
    r"\b([A-Za-z][A-Za-z0-9_]*)\s*=\s*([A-Za-z][A-Za-z0-9_]*)" + _EQUALITY_END
)
_DERIVATION = re.compile(r"\b(?:derive|deduce|imply|suy ra)\b", re.I)
_FORMULA = re.compile(r"\b(?:equation|linear system|formula|hệ tuyến tính|công thức|phương trình)\b", re.I)
_EXPONENT = re.compile(r"[A-Za-z0-9+−-]{1,8}")
_TERM = r"(?:[\w \t.+−-]|\^\{[A-Za-z0-9+−-]{1,8}\})+"
_SINGLE_LINE = re.compile(rf"{_TERM}={_TERM}")
_QUANTITY_REQUEST = re.compile(
    r"\b(?:how many|minimum number of|fewest|at least how many|bao nhiêu|số lượng tối thiểu)\b", re.I
)
_MINIMUM_REQUEST = re.compile(r"\b(?:minimum|fewest|at least|lower bound|tối thiểu|ít nhất|cận dưới)\b", re.I)
_EXISTENCE_START = re.compile(
    r"^(?:theorem|lemma|proposition)\s+\d+(?:\.\d+)*[.:]\s+there exists?\b", re.I
)
_STRONGER_CLAIM = re.compile(
    r"\b(?:minimal|minimum|fewest|least|smallest|optimal|sharp|exactly|at most|at least|"
    r"necessary|lower bound|"
    r"only if|if and only if|cannot|tight|no (?:fewer|less|more|smaller)|for every)\b",
    re.I,
)
_MULTIPART_OR_HYPOTHETICAL = re.compile(
    r"\b(?:why|prove|compare|suppose|instead|and what|and how|tại sao|chứng minh|"
    r"so sánh|giả sử|thay bằng|và bao nhiêu|và giải thích)\b",
    re.I,
)
_QUANTITY_UNITS = {
    "weights": "trọng số",
    "parameters": "tham số",
    "nodes": "nút",
    "samples": "mẫu",
}
_COUNT = r"(?:\d+[a-z]?|[a-z])(?:\s*[+−-]\s*(?:\d+[a-z]?|[a-z]))*"
_GREEK_NAMES = dict(zip(
    "alpha beta gamma delta epsilon eta theta kappa lambda mu rho sigma tau phi psi omega".split(),
    "αβγδεηθκλμρστφψω",
))
_SYMBOL = "|".join((*_GREEK_NAMES, *_GREEK_NAMES.values()))
_PARAMETER_PAIR = re.compile(
    rf"(?<!\w)({_SYMBOL})\b\s*(?:,?\s+(?:and|và)|,|&)\s+"
    rf"(?:[\w-]+\s+){{0,2}}?({_SYMBOL})\b", re.I,
)
_PARAMETER_VALUES = re.compile(r"\b(?:(?:what|which) (?:specific )?values|giá trị nào|bằng bao nhiêu)\b", re.I)
_PARAMETER_INDEX = r"(?:\([a-zA-Z0-9]{1,3}\)|[₀-₉]+|_\w+)?"
_FUNCTION = r"(?<!\w)[^\W\d]\w{0,23}\s*\(\s*[^\W\d]\w{0,15}(?:\s*,\s*[^\W\d]\w{0,15}){0,3}\s*\)"
_ADDEND_REQUEST = re.compile(r"\b(?:cộng thêm gì ngoài|(?:what|which)\s+(?:term\s+)?is\s+added)\b", re.I)
_IMPLICATION_REQUEST = re.compile(
    r"\b(?:what does (?:that|it|this|the (?:formula|equation|result)) (?:show|imply|tell)|"
    r"what is the implication|(?:cho thấy|hàm ý|suy ra) điều gì)\b", re.I,
)
_OPERATOR_NAME = re.compile(r"\b(?:Hessian|Jacobian|Laplacian)\b", re.I)
_PROSE_WORD = re.compile(r"[A-Za-z]{2,}")
_FORMULA_CONTROLS = dict.fromkeys((*range(9), *range(11, 32)))
_PROOF_QUESTION = re.compile(r"\b(?:why|prove|proof|tại sao|vì sao|chứng minh|lập luận)\b", re.I)
_STATEMENT_QUESTION = re.compile(
    r"\b(?:what|state|claim|assert|guarantee|nêu|phát biểu|nói|khẳng định|cho biết)\b", re.I,
)
_PROOF_END = re.compile(r"(?:[∎□■]|\bQ\.?E\.?D\.?)\s*$", re.I)
_ZERO_ENTRIES = re.compile(
    r"\b(?:(?:the\s+)?matrix(?:\s+\w+)?\s+is\s+(?:upper|lower)[- ]triangular"
    r"(?:,\s*that is,|\s+and)\s+)?(?:all\s+)?(?:the\s+)?(?:entries|elements)\s+"
    r"(?:with|for)\s+[a-z]\s*[<>]\s*[a-z]\s+"
    r"(?:vanish|are zero)\b", re.I,
)


def find_numbered_statement(pdf_path: Path, question: str) -> dict | None:
    """Find a unique printed result and its adjacent proof when the question asks for one."""
    from src.parser import (
        _anchored_pdf_page, _math_statement_regions, _MATH_STATEMENTS, _NUMBERED_REFERENCE, _question_anchor,
    )

    details = _question_anchor(question)
    if (not details or details[0] not in _MATH_STATEMENTS or len(_NUMBERED_REFERENCE.findall(question)) != 1
            or question.count("?") > 1):
        return None
    wants_proof = bool(_PROOF_QUESTION.search(question))
    if not wants_proof and (not _STATEMENT_QUESTION.search(question) or _QUANTITY_REQUEST.search(question)):
        return None
    label, number, _ = details
    with pymupdf.open(pdf_path) as document:
        n = _anchored_pdf_page(document, question)
        if n is None:
            return None
        page = document[n - 1]
        matches = list(_math_statement_regions(page, label, number))
        regions = [bbox for bbox, bold in matches if bold] or [bbox for bbox, _ in matches]
        if len(regions) != 1:
            return None
        area = pymupdf.Rect(regions[0])
        statement = page.get_text(clip=area).translate(_FORMULA_CONTROLS).strip()
        if not re.search(r"[.!?]$", statement) or len(statement.split()) < 6:
            return None
        content = statement
        proof_relation = ""
        if wants_proof:
            proof = _attached_proof(page, area, label, number)
            if proof is None:
                return None
            proof_area, proof_text = proof
            area |= proof_area
            content += "\n\n" + proof_text
            if zeros := _ZERO_ENTRIES.search(" ".join(proof_text.split())):
                proof_relation = zeros.group()
        if len(content) > 2200 or area.height > 260:
            return None
        bbox = (pymupdf.Rect(area.x0 - 3, area.y0 - 2, area.x1 + 3, area.y1 + 2) & page.rect)
    return {
        "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-{label}-{number}",
        "section": f"{label.title()} {number}", "type": "math", "bbox": list(bbox),
        "content": content, "includes_proof": wants_proof, "proof_relation": proof_relation,
    }


def _attached_proof(page, statement, label, number):
    """Keep proof blocks in the same column through a printed ending or next result."""
    from src.parser import _RESULT_START

    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    blocks = sorted(((pymupdf.Rect(row[:4]), row[4].strip()) for row in page.get_text("blocks", flags=flags)),
                    key=lambda row: (row[0].y0, row[0].x0))
    after = [(box, text) for box, text in blocks if box.y0 >= statement.y1 - 2 and abs(box.x0 - statement.x0) <= 12]
    proof_start = re.compile(rf"^(?:proof|chứng minh)(?:\s+of\s+{label}\s+{re.escape(number)})?\s*[.:]", re.I)
    if not after or after[0][0].y0 - statement.y1 > 18 or not proof_start.match(after[0][1]):
        return None
    start, _ = after[0]
    area = pymupdf.Rect(start)
    content = []
    for box, text in blocks:
        if box.y0 < start.y0:
            continue
        if content and abs(box.x0 - statement.x0) <= 12 and _RESULT_START.match(text):
            return (area, "\n".join(content)) if re.search(r"[.!?]$", content[-1]) else None
        if not statement.x0 - 6 <= box.x0 < box.x1 <= max(start.x1, statement.x1) + 12:
            continue
        if content and (box.y0 - area.y1 > 48 or _RESULT_START.match(text)):
            return None
        area |= box
        content.append(text.translate(_FORMULA_CONTROLS))
        if _PROOF_END.search(text):
            return area, "\n".join(content)
    return None


def find_formula_implication(pdf_path: Path, question: str, evidence: list[dict]) -> dict | None:
    """Keep the displayed formula and the prose that establishes its interpretation."""
    if not _IMPLICATION_REQUEST.search(question) or question.count("?") > 2:
        return None
    names = {value.casefold() for value in _OPERATOR_NAME.findall(question)}
    calls = {re.sub(r"\s+", "", value) for value in re.findall(_FUNCTION, question)}
    if len(names) + len(calls) != 1:
        return None
    subject = names.pop() if names else ""
    if subject and not (_FORMULA.search(question) or re.search(rf"\bwhat is the {subject}\b", question, re.I)):
        return None
    equality = re.compile(rf"^{re.escape(calls.pop())}=(?=[^=])") if calls else None
    subject_pattern = re.compile(rf"\b{re.escape(subject)}\b", re.I) if subject else None
    candidates = []
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for n in _evidence_pages(evidence):
            if not 1 <= n <= document.page_count:
                continue
            page = document[n - 1]
            blocks = [(pymupdf.Rect(block[:4]), block[4]) for block in page.get_text("blocks", flags=flags)]
            prose = [(box, text) for box, text in blocks if len(_PROSE_WORD.findall(text)) >= 8]
            if equality:
                # Match the requested expression on the left of an equality, outside derivative notation.
                regions = _quoted_equalities(blocks, prose, equality)
            else:
                regions = _explained_displays(blocks, prose, subject_pattern)
            for area, explanation in regions:
                bbox = pymupdf.Rect(area.x0 - 3, area.y0 - 3, area.x1 + 3, area.y1 + 3) & page.rect
                content = page.get_text(clip=bbox).translate(_FORMULA_CONTROLS).strip()
                claim = re.search(
                    rf"\b(?:the\s+)?{re.escape(subject)}\s+"
                    r"(?:is not a function of|does not depend on|is independent of)\s+[^.;\n]{1,60}\.",
                    " ".join(explanation.split()), re.I,
                ) if subject else None
                candidates.append({
                    "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-formula-implication",
                    "section": "Công thức và ý nghĩa", "type": "math", "bbox": list(bbox),
                    "content": content, "stated_relation": claim.group() if claim else "",
                })
                if len(candidates) > 1:
                    return None
    return candidates[0] if candidates else None


def _quoted_equalities(blocks, prose, equality):
    for box, text in blocks:
        if not equality.match(re.sub(r"\s+", "", text)) or len(text.splitlines()) > 2:
            continue
        leading = [before for before, _ in prose if before.x0 <= box.x0 < box.x1 <= before.x1 + 5
                   and 0 <= box.y0 - before.y1 <= 18]
        area = box | max(leading, key=lambda before: before.y1) if leading else box
        yield area, ""


def _explained_displays(blocks, prose, subject):
    for leading, introduction in prose:
        following = [(box, text) for box, text in prose if abs(box.x0 - leading.x0) <= 12
                     and -2 <= box.y0 - leading.y1 <= 95 and abs(box.x1 - leading.x1) <= 28]
        if not following:
            continue
        trailing, explanation = min(following, key=lambda item: item[0].y0)
        if trailing.y0 - leading.y1 < 4 or not subject.search(introduction + " " + explanation):
            continue
        bridge = [text for box, text in blocks if leading.x0 - 3 <= box.x0 < box.x1 <= leading.x1 + 5
                  and leading.y1 <= (box.y0 + box.y1) / 2 < trailing.y0]
        displayed = " ".join(bridge)
        if "=" in displayed and re.search(r"[∇∂]|:=", displayed):
            yield leading | trailing, explanation


def find_formula_addend(pdf_path: Path, question: str) -> dict | None:
    """Find one printed function assignment when asked what term is added."""
    if (not _ADDEND_REQUEST.search(question) or question.count("?") > 1
            or _MULTIPART_OR_HYPOTHETICAL.search(question)):
        return None
    functions = {re.sub(r"\s+", "", match) for match in re.findall(_FUNCTION, question)}
    if len(functions) != 1:
        return None
    name = functions.pop()
    signature = r"\s*".join(re.escape(part) for part in re.split(r"([(),])", name) if part)
    assignment = re.compile(rf"(?<!\w){signature}\s*=\s*(?!=)")
    base = re.compile(rf"(?:{_FUNCTION}|[\w.]+)\s*\+")
    candidates = []
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for page in document:
            lines = [
                (pymupdf.Rect(line["bbox"]), "".join(span["text"] for span in line["spans"]))
                for block in page.get_text("dict", flags=flags)["blocks"]
                for line in block.get("lines", []) if line["dir"] == (1.0, 0.0)
            ]
            for box, value in lines:
                matches = list(assignment.finditer(value))
                if len(matches) > 1:
                    return None
                if not matches or (first := base.match(value, matches[0].end())) is None:
                    continue
                region = _assignment_region(box, lines)
                if first.end() == len(value.rstrip()) and region.x1 <= box.x1:
                    continue
                bbox = pymupdf.Rect(region.x0 - 3, region.y0 - 3, region.x1 + 3, region.y1 + 3) & page.rect
                n = page.number + 1
                candidates.append({
                    "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-formula-addend",
                    "section": name, "type": "math", "bbox": list(bbox),
                    # The image preserves sums and subscripts that native text can split or mislabel.
                    "content": value[matches[0].start():first.end()],
                })
                if len(candidates) > 1:
                    return None
    return candidates[0] if candidates else None


def _assignment_region(anchor, lines):
    """Join nearby fragments on the baseline and include limits immediately above or below."""
    height = anchor.height
    middle = (anchor.y0 + anchor.y1) / 2
    area = pymupdf.Rect(anchor)
    for box, _ in sorted(lines, key=lambda line: line[0].x0):
        if not anchor.x1 - 1 <= box.x0 <= area.x1 + height * 0.75:
            continue
        if abs((box.y0 + box.y1) / 2 - middle) <= height * 0.40:
            area |= box
    right = area.x1
    for box, _ in lines:
        if (anchor.x1 - 1 <= box.x0 < box.x1 <= right + 1 and box.height <= height * 0.8
                and abs((box.y0 + box.y1) / 2 - middle) <= height * 1.10):
            area |= box
    return area


def find_parameter_assignments(pdf_path: Path, question: str, evidence: list[dict]) -> dict | None:
    """Keep two named assignments and nearby prose in one image and text region."""
    pairs = _PARAMETER_PAIR.findall(question)
    if len(pairs) != 1 or not _PARAMETER_VALUES.search(question) or question.count("?") > 1:
        return None
    symbols = [_GREEK_NAMES.get(name.casefold(), name.casefold()) for name in pairs[0]]
    if symbols[0] == symbols[1]:
        return None
    assignments = [re.compile(rf"(?<!\w){symbol}{_PARAMETER_INDEX}\s*=(?!=)") for symbol in symbols]
    candidates = []
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for n in _evidence_pages(evidence):
            if not 1 <= n <= document.page_count:
                continue
            page = document[n - 1]
            blocks = [
                (pymupdf.Rect(block["bbox"]), [
                    (pymupdf.Rect(line["bbox"]), "".join(span["text"] for span in line["spans"]), line["spans"])
                    for line in block["lines"] if line["dir"] == (1.0, 0.0)
                ])
                for block in page.get_text("dict", flags=flags)["blocks"] if "lines" in block
            ]
            locations = [
                [(line_box, block_box) for block_box, lines in blocks for line_box, text, _ in lines
                 for _ in pattern.finditer(text)]
                for pattern in assignments
            ]
            if any(len(found) != 1 for found in locations):
                continue
            (first, first_block), (second, second_block) = sorted(
                (found[0] for found in locations), key=lambda location: location[0].y0
            )
            if abs(first.x0 - second.x0) > 18 or second.y0 - first.y1 > 20:
                continue
            area = first_block | second_block
            if area.height > 90:
                continue
            nearby = [box for box, _ in blocks
                      if area.y0 - 56 <= box.y0 < area.y0 and box.y1 <= area.y0 + 2
                      and abs(box.x0 - area.x0) <= 18]
            for block in nearby:
                area |= block
            bbox = pymupdf.Rect(area.x0 - 2, area.y0 - 2, area.x1 + 2, area.y1 + 3) & page.rect
            lines = [line for box, rows in blocks if bbox.contains(box) for line in rows]
            candidates.append({
                "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-parameter-assignments",
                "section": "Giá trị tham số", "type": "math", "bbox": list(bbox),
                "content": _restore_standalone_radicals(page, lines),
            })
    return candidates[0] if len(candidates) == 1 else None


def _restore_standalone_radicals(page, lines):
    """Restore a split Computer Modern square root only when its bar fixes the scope."""
    text = [value for _, value, _ in lines]
    for i, (box, value, spans) in enumerate(lines[1:-1], start=1):
        if value not in {"p", "√", "\ufffd"} or len(spans) != 1 or not spans[0]["font"].startswith("CMEX"):
            continue
        previous_box, previous, _ = lines[i - 1]
        operand_box, operand_text, _ = lines[i + 1]
        if not previous.rstrip().endswith("=") or not 0 <= box.x0 - previous_box.x1 <= 5:
            continue
        bars = [pymupdf.Rect(bounds) for kind, bounds in page.get_bboxlog()
                if kind in {"fill-imgmask", "stroke-path", "fill-path"}]
        baseline = spans[0]["origin"][1]
        bars = [bar for bar in bars if bar.width >= 3 and 0 < bar.height <= 1.5
                and abs(bar.x0 - box.x1) <= 0.5 and abs(bar.y1 - baseline) <= 0.5
                and abs(operand_box.x0 - bar.x0) <= 0.5 and operand_box.y0 - 2 <= bar.y0 < operand_box.y1]
        if len(bars) != 1:
            continue
        bar = bars[0]
        clip = pymupdf.Rect(bar.x0 - 0.2, operand_box.y0 - 0.2, bar.x1 + 0.2, operand_box.y1 + 0.2)
        prefixes = {line.strip() for line in page.get_text(clip=clip).splitlines()
                    if line.strip() and operand_text.startswith(line.strip())}
        if len(prefixes) != 1:
            continue
        operand = prefixes.pop()
        # If the bar stops inside a word or a delimited expression, leave the image authoritative.
        suffix = operand_text[len(operand):]
        if (suffix and suffix[0].isalnum()) or any(operand.count(a) != operand.count(b) for a, b in ("()", "[]", "{}")):
            continue
        text[i - 1] = f"{previous.rstrip()} sqrt({operand}){suffix}"
        text[i:i + 2] = ["", ""]
    return "\n".join(line for line in text if line.strip())


def _evidence_pages(evidence):
    return sorted({
        number for item in evidence
        for number in range(item["page_start"], item["page_end"] + 1)
    })


def find_existence_bound(pdf_path: Path, question: str) -> dict | None:
    """Read a named theorem's construction count when it states existence."""
    from src.parser import _anchored_pdf_page, _math_statement_regions, _question_anchor

    details = _question_anchor(question)
    if (
        not details or details[0] not in {"theorem", "lemma", "proposition"}
        or not _QUANTITY_REQUEST.search(question) or question.count("?") > 1
        or _MULTIPART_OR_HYPOTHETICAL.search(question)
    ):
        return None
    units = [unit for unit, translation in _QUANTITY_UNITS.items()
             if re.search(rf"\b(?:{unit}|{translation})\b", question, re.I)]
    if not units:
        return None

    label, number, _ = details
    with pymupdf.open(pdf_path) as document:
        page_number = _anchored_pdf_page(document, question)
        if page_number is None:
            return None
        page = document[page_number - 1]
        regions = [bbox for bbox, bold in _math_statement_regions(page, label, number) if bold]
        if len(regions) != 1:
            return None
        bbox = regions[0]
        text = " ".join(unicodedata.normalize("NFKC", page.get_text(clip=bbox)).split())
    # A longer declaration can place a bound or qualifications in later sentences.
    if not _EXISTENCE_START.match(text) or _STRONGER_CLAIM.search(text) or not text.endswith("."):
        return None
    statement = re.sub(r"^(?:theorem|lemma|proposition)\s+\d+(?:\.\d+)*[.:]\s+", "", text, flags=re.I)
    if re.search(r"[.!?]\s|[!?]", statement[:-1]):
        return None
    matches = [
        (m[1], unit)
        for unit in units
        for m in re.finditer(rf"\b(?:with|and)\s+({_COUNT})\s+{unit}\b", statement, flags=re.I)
    ]
    if len(matches) != 1:
        return None
    count, unit = matches[0]
    rendered = f"${count.replace('−', '-')}$" if not count.isdecimal() else count
    description = f"Định lý khẳng định tồn tại cấu hình với {rendered} {_QUANTITY_UNITS[unit]}"
    if _MINIMUM_REQUEST.search(question):
        description += ", nên phát biểu này cho một số lượng đủ và chưa xác lập số tối thiểu"
    return {"answer": f"{description} [Trang {page_number}].",
            "page": page_number, "bbox": list(bbox)}


def _superscript_text(line):
    spans = line["spans"]
    baseline = max(spans, key=lambda span: span["size"])
    result = []
    for span in spans:
        text = span["text"]
        is_raised = baseline["origin"][1] - span["origin"][1] > baseline["size"] * 0.16
        if (
            result and span["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT
            and span["size"] <= baseline["size"] * 0.85 and is_raised
            and not text.startswith(" ") and _EXPONENT.fullmatch(text.strip())
        ):
            result.append("^{" + text.strip() + "}" + text[len(text.rstrip()):])
        else:
            result.append(text)
    return "".join(result).strip()


def find_derived_equation(pdf_path: Path, question: str, evidence: list[dict]) -> dict | None:
    """Locate a displayed result following one equality quoted in the question."""
    if not _DERIVATION.search(question) or not _FORMULA.search(question):
        return None
    equalities = set(_EQUALITY.findall(question))
    if len(equalities) != 1:
        return None
    left, right = equalities.pop()
    anchor = re.compile(rf"\b{re.escape(left)}\s*=\s*{re.escape(right)}" + _EQUALITY_END)
    candidates = []
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for n in _evidence_pages(evidence):
            if not 1 <= n <= document.page_count:
                continue
            page = document[n - 1]
            lines = [
                (pymupdf.Rect(line["bbox"]), _superscript_text(line))
                for block in page.get_text("dict", flags=flags)["blocks"]
                for line in block.get("lines", [])
                if line["spans"] and line["dir"] == (1.0, 0.0)
            ]
            lines.sort(key=lambda line: (line[0].y0, line[0].x0))
            for box, prose in lines:
                if not anchor.search(prose):
                    continue
                nearby = [
                    (rect, text) for rect, text in lines
                    if box.x0 - 10 <= rect.x0 < box.x1 and box.x0 < rect.x1 <= box.x1 + 16
                    and box.y0 - 25 <= rect.y0 <= box.y0 + 125
                ]
                displays = [
                    (rect, text) for rect, text in nearby
                    if box.y1 < rect.y0 < box.y1 + 58 and rect.x0 > box.x0 + 24
                    and len(text) <= 65 and _SINGLE_LINE.fullmatch(text) and "^{" in text and "}^{" not in text
                ]
                if len(displays) == 1:
                    display, equation = displays[0]
                    area = pymupdf.Rect(box.x0 - 8, box.y0 - 25, box.x1 + 12, display.y1 + 92)
                    candidates.append({
                        "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-derived-equation",
                        "section": "Phương trình suy ra", "type": "math",
                        "content": "\n".join(text for _, text in nearby) + f"\n\nPhương trình hiển thị: {equation}",
                        "bbox": list(area & page.rect),
                    })
    return candidates[0] if len(candidates) == 1 else None
