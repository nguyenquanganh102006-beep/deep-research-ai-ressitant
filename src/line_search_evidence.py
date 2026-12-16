"""Read explicit step reduction factors and trial limits from PDF prose."""

import re
import unicodedata
from pathlib import Path

import pymupdf


_SEARCH = re.compile(r"\b(?:backtracking|line[- ]search)\b", re.I)
_FACTOR_REQUEST = re.compile(r"\b(?:reduction factor|multiplicative factor|shrink factor|t[ỉỷ] lệ nhân|hệ số (?:nhân|co|giảm))\b", re.I)
_LIMIT_REQUEST = re.compile(
    r"\b(?:maximum (?:number of )?(?:trials|attempts|searches)|"
    r"at most how many (?:trials|attempts|searches)|(?:tối đa|giới hạn)\b.{0,30}\blần thử)\b",
    re.I,
)
_MULTIPART = re.compile(r"\b(?:and (?:why|what|how)|compare|và (?:nêu|giải thích|bao nhiêu)|so sánh)\b", re.I)
_FACTOR_VALUE = r"(?:\d+/\d+|\d+\.\d+)"
_LIMIT_VALUE = r"(?:[1-9]\d*)"
_NAME = r"[^\W\d_]"
_SCIENTIFIC_SUFFIX = r"(?![\w/]|\.\d|\s*[×*])"
_DESCRIBED_SHRINK = re.compile(r"\b(?:shrink|reduce|decrease)\s+[^.]{1,65}\bexponentially\s+until\b", re.I)
_FACTOR = re.compile(
    rf"\b(?:step[- ]?size|step length)\s+by a factor of\s+({_FACTOR_VALUE}|{_NAME})"
    + _SCIENTIFIC_SUFFIX,
    re.I,
)
_LIMIT = re.compile(
    rf"\b(?:number of (?:searches|trials|attempts)[^.]*? is limited to\s+"
    rf"({_LIMIT_VALUE}|{_NAME}){_SCIENTIFIC_SUFFIX}|"
    rf"at most\s+({_LIMIT_VALUE}|{_NAME})\s+(?:line[- ]search )?(?:searches|trials|attempts)\b)",
    re.I,
)


def _source_block(page, bbox):
    return {"page": page, "bbox": list(bbox)}


def find_line_search_setting(pdf_path: Path, question: str) -> tuple[str, list[dict]] | None:
    """Use a documented value or state what the selected method paragraph supplies."""
    if not _SEARCH.search(question) or _MULTIPART.search(question) or question.count("?") > 1:
        return None
    asks_factor = bool(_FACTOR_REQUEST.search(question))
    asks_limit = bool(_LIMIT_REQUEST.search(question))
    if asks_factor == asks_limit:
        return None

    blocks = []
    with pymupdf.open(pdf_path) as document:
        for page in document:
            for block in page.get_text("blocks", flags=pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES):
                if block[6] != 0:
                    continue
                raw = re.sub(r"(?<=\w)-\n(?=\w)", "", block[4])
                text = " ".join(unicodedata.normalize("NFKC", raw).split())
                blocks.append((page.number + 1, block[:4], text))

    active_pages = {page for page, _, text in blocks if _SEARCH.search(text)}
    pattern = _FACTOR if asks_factor else _LIMIT
    numeric = _FACTOR_VALUE if asks_factor else _LIMIT_VALUE
    label = "Hệ số nhân của bước" if asks_factor else "Số lần tìm kiếm tối đa"
    hits = [(page, bbox, text, next(value for value in match.groups() if value)) for page, bbox, text in blocks
            if page in active_pages for match in pattern.finditer(text)]
    values = {}
    for page, bbox, text, value in hits:
        method = _source_block(page, bbox)
        if re.fullmatch(numeric, value):
            values.setdefault(value, [method])
            continue
        symbol = re.compile(rf"(?<!\w){re.escape(value)}\s*=\s*({numeric})" + _SCIENTIFIC_SUFFIX)
        assigned = False
        for value_page, value_bbox, value_text in blocks:
            if not (_SEARCH.search(value_text)
                    or (value_page == page and value_text == text)):
                continue
            for found in symbol.finditer(value_text):
                assigned = True
                settings = _source_block(value_page, value_bbox)
                values.setdefault(found[1], [method] if settings == method else [method, settings])
        if not assigned:
            return None

    if len(values) == 1:
        value, sources = next(iter(values.items()))
        citations = " ".join(f"[Trang {page}]" for page in sorted({src["page"] for src in sources}))
        return f"{label} trong thiết lập được mô tả là **{value}** {citations}.", sources
    if hits:
        return None
    # Do not infer a numeric factor from "exponentially" or a trial cap from
    # an objective-based stopping condition.
    possible_value = re.compile(
        r"\b(?:factor|ratio|halv\w+|twice)\b" if asks_factor
        else r"\b(?:trials|attempts|backtracks|iterations|searches|cap(?:ped)?)\b",
        re.I,
    )
    descriptions = [
        (page, bbox) for page, bbox, text in blocks
        if _SEARCH.search(text) and _DESCRIBED_SHRINK.search(text) and not possible_value.search(text)
    ]
    if len(descriptions) == 1:
        page, bbox = descriptions[0]
        answer = f"Đoạn mô tả line search chưa nêu {label.lower()} bằng một giá trị cụ thể [Trang {page}]."
        return answer, [_source_block(page, bbox)]
    return None
