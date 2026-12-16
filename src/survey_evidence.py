"""Follow a survey table's reference to its printed collection protocol."""

import re
import unicodedata

import pymupdf


_RESPONSES = r"(?:câu trả lời|lượt (?:trả lời|bình chọn|đánh giá)|phiếu(?: bầu)?|(?:participant |human )?(?:responses|votes|ratings|judgments|judgements))"
_PEOPLE = r"(?:người tham gia|người đánh giá|participants|respondents|raters|annotators|subjects)"
_COUNT_QUERY = re.compile(
    rf"\b(?:how many|number of|total number of|bao nhiêu|tổng số|số lượng)\s+(?P<field>{_RESPONSES}|{_PEOPLE})\b",
    re.I,
)
_APPENDIX_LINK = re.compile(
    r"\b(?:more|further|additional) (?:details|information) (?:can be found )?in\s+"
    r"(?:(?:appendix|sec(?:tion)?\.?)\s+)?([a-z]\.\d+(?:\.\d+)*)(?!\w|\.\d)", re.I,
)
_STUDY_TITLE = r"(?:user study|human evaluation|human preference study|preference study|participant study)"
_TABLE_LINK = re.compile(r"\b(?:table|tab\.)\s+([a-z]?\d+(?:\.\d+)*)(?!\w|\.\d)", re.I)
_HEADING = re.compile(r"^(?:[A-Z](?:\.\d+)*|\d+(?:\.\d+)+)\s+[A-Z][A-Za-z]", re.M)
_TWO_CHOICES = re.compile(r"\b(?:2|two)[ -]alternative (?:forced?|force)[ -]choice\b", re.I)
_COUNT_WORD = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)"
_COUNT_VALUE = rf"(?:\d{{1,7}}(?:[, ]\d{{3}})*|{_COUNT_WORD}(?:[ -]{_COUNT_WORD}){{0,3}})"
_COUNT_ENTITY = r"(?:votes?|responses?|ratings?|judg(?:e)?ments?|raters?|participants?|annotators?|subjects?|respondents?|evaluators?|volunteers?)"
_DOCUMENTED_COUNT = re.compile(
    rf"\b{_COUNT_VALUE}\s+(?:(?:valid|unique|human|participant|total|independent|individual|recorded)\s+){{0,3}}{_COUNT_ENTITY}\b|"
    rf"\b{_COUNT_ENTITY}\s*(?:\(\s*)?(?:(?:n\s*)?=|:|numbered|totalled|totaled|total of)\s*{_COUNT_VALUE}\b|"
    rf"\b(?:number|total) of (?:the )?{_COUNT_ENTITY}\b.{{0,24}}\b(?:was|were|is|are|=|:)\s*{_COUNT_VALUE}\b|"
    rf"\b{_COUNT_VALUE}\s+(?:người tham gia|lượt trả lời|phiếu bầu|câu trả lời)\b", re.I,
)
_NUMBERED_LABEL = re.compile(r"\b(?:task|table|tab\.|figure|fig\.)\s*[-–:]?\s*\d+(?:\.\d+)*\b", re.I)


def find_study_protocol(pdf_path, table, question):
    """Return linked methodology and an absence answer only in the scope it supports."""
    request = list(_COUNT_QUERY.finditer(question))
    if len(request) != 1 or question.count("?") > 1 or table.get("parts") or table.get("text_source") == "ocr":
        return None
    caption = table["content"].partition("\n\n")[0]
    links = {label.casefold() for label in _APPENDIX_LINK.findall(_clean(caption))}
    number = table["section"].removeprefix("Table ").casefold()
    if len(links) != 1 or not number:
        return None
    section = links.pop()
    heading = re.compile(rf"^\s*{re.escape(section)}\s+{_STUDY_TITLE}\s*$", re.I)
    candidates = []
    reported = []
    table_text = _NUMBERED_LABEL.sub(" ", _clean(table["content"]))
    has_documented_count = bool(_DOCUMENTED_COUNT.search(table_text))
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for page in document:
            blocks = page.get_text("blocks", flags=flags)
            for block in blocks:
                text = _clean(block[4])
                if _DOCUMENTED_COUNT.search(_NUMBERED_LABEL.sub(" ", text)):
                    has_documented_count = True
                    refs = {label.casefold() for label in _TABLE_LINK.findall(text)}
                    if refs == {number} and len(text) <= 1700:
                        n = page.number + 1
                        reported.append({
                            "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-study-count-{len(reported) + 1}",
                            "section": "Số lượt khảo sát", "type": "text", "content": text,
                        })
                if not heading.fullmatch(text):
                    continue
                source = _protocol_excerpt(page, block, blocks, number, section)
                if source:
                    candidates.append(source)
    if len(candidates) != 1:
        return None
    excerpt = candidates[0]
    excerpt["reported_counts"] = [item for item in reported if item["content"] not in _clean(excerpt["content"])][:2]
    answer = None
    protocol_text = _clean(excerpt["content"])
    if (not has_documented_count and not re.search(r"\b(?:n|sample size)\s*[:=]\s*\d+\b", f"{table_text} {protocol_text}", re.I)
            and _TWO_CHOICES.search(protocol_text)):
        asks_responses = re.fullmatch(_RESPONSES, request[0]["field"], re.I)
        quantity = "tổng số lượt trả lời" if asks_responses else "số người tham gia"
        answer = (
            f"Phụ lục mô tả mỗi lượt đánh giá là một lựa chọn bắt buộc giữa hai phương án. "
            f"Bảng và đoạn phương pháp này chưa nêu {quantity} dùng để tính tỷ lệ "
            f"[Trang {table['page_start']}] [Trang {excerpt['page_start']}]."
        )
    return excerpt, answer


def _protocol_excerpt(page, heading, blocks, number, section):
    box = pymupdf.Rect(heading[:4])
    selected = []
    for block in sorted(blocks, key=lambda row: row[1]):
        text = block[4].strip()
        if block[1] < heading[3] - 1 or abs(block[0] - heading[0]) > 12 or text.isdecimal():
            continue
        if block[1] - box.y1 > 24 or _HEADING.match(_clean(text)):
            break
        selected.append(text)
        box |= pymupdf.Rect(block[:4])
    content = "\n\n".join(selected)
    refs = {value.casefold() for value in _TABLE_LINK.findall(_clean(content))}
    if refs != {number} or not content or len(content) > 1900 or content[-1] not in ".!?":
        return None
    n = page.number + 1
    bbox = (pymupdf.Rect(box.x0 - 2, box.y0 - 2, box.x1 + 2, box.y1 + 2) & page.rect)
    return {"page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-study-{section}",
            "section": _clean(heading[4]), "type": "text", "content": content, "bbox": list(bbox)}


def _clean(text):
    text = unicodedata.normalize("NFKC", text)
    return " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text).split())
