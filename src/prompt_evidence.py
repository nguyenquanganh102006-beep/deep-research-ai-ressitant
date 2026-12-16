"""Ground requests for an exact prompt in the PDF's printed evidence."""

import re
import unicodedata
from pathlib import Path

import pymupdf


_FULL_PROMPT = re.compile(
    r"\b(?:(?:full|complete|verbatim|exact)\s+(?:system\s+|user\s+)?prompt|"
    r"prompt (?:đầy đủ|nguyên văn)|(?:chép|quote|transcribe)\b.{0,30}\bprompt)\b",
    re.I,
)
_FIGURE = re.compile(r"\b(?:figure|fig\.?|hình)\s+(\d+(?:\.\d+)*)(?!\w|\.\d)", re.I)
_CAPTION = re.compile(r"^\s*(?:Figure|Fig\.?|Table)\s+\d+(?:\.\d+)*\s*[:.|]", re.I)
_SHOT = re.compile(r"\b(\d+)\s*[-– ]\s*shot\b", re.I)
_BENCHMARK = re.compile(r"\b[A-Z][A-Z0-9-]{2,}\b")
_PROMPT = re.compile(r"\bprompt\b", re.I)
_PROMPT_ARTIFACT = re.compile(
    r"\b(?:prompt template|prompt used|full prompt|exact prompt|prompt is (?:included|shown)|"
    r"demonstrations (?:are|were) (?:shown|listed))\b", re.I
)
_SCORE_LABEL = re.compile(r"\b(?:accuracy|performance|results?|scores?)\b", re.I)
_ROLE = re.compile(r"\[(System|User) Prompt\]", re.I)


def _quoted_prompt(document, pages, number, question):
    caption_pattern = re.compile(rf"^\s*(?:Figure|Fig\.?)\s+{re.escape(number)}\s*[:.|](?!\d)", re.I)
    matches = [(n, block) for n, blocks in pages for block in blocks
               if caption_pattern.match(block[4]) and _PROMPT.search(block[4])]
    if len(matches) != 1:
        return None
    page_number, caption = matches[0]
    page = document[page_number - 1]
    boxes = []
    for drawing in page.get_drawings():
        box = drawing["rect"]
        if not (box.width >= 100 and box.height >= 38 and 0 <= caption[1] - box.y1 <= 20
                and box.x0 <= caption[0] and caption[2] <= box.x1):
            continue
        text = page.get_text(clip=box, sort=True).strip()
        if len(text) >= 80 and _ROLE.search(text) and not _CAPTION.search(text):
            boxes.append((box, text))
    if not boxes or len({" ".join(text.split()) for _, text in boxes}) != 1:
        return None
    box, text = min(boxes, key=lambda candidate: candidate[0].get_area())
    requested_roles = {role.casefold() for role in re.findall(r"\b(system|user)\s+prompt\b", question, re.I)}
    if len(requested_roles) == 1:
        roles = list(_ROLE.finditer(text))
        sections = [
            text[role.start():roles[i + 1].start() if i + 1 < len(roles) else len(text)].strip()
            for i, role in enumerate(roles) if role[1].casefold() in requested_roles
        ]
        if len(sections) != 1:
            return None
        text = sections[0]
    fence = "`" * max(3, max(map(len, re.findall(r"`+", text)), default=0) + 1)
    result = f"Prompt in trong Hình {number} [Trang {page_number}].\n\n{fence}text\n{text}\n{fence}"
    return result, {"page": page_number, "bbox": list(box | pymupdf.Rect(caption[:4]))}


def find_prompt_evidence(pdf_path: Path, question: str) -> tuple[str, dict] | None:
    if not _FULL_PROMPT.search(question) or question.count("?") > 1:
        return None
    figures = set(_FIGURE.findall(question))
    shot = _SHOT.search(question)
    names = set(_BENCHMARK.findall(question)) - {"PDF", "LLM", "QA"}
    if len(figures) > 1 or (not figures and (not shot or not names)):
        return None

    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        pages = [(page.number + 1, page.get_text("blocks", flags=flags)) for page in document]
        if figures:
            return _quoted_prompt(document, pages, next(iter(figures)), question)

    mentions = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(names))) + r")\b", re.I)
    reports = []
    for number, blocks in pages:
        parts = [(block, " ".join(unicodedata.normalize("NFKC", block[4]).split())) for block in blocks]
        for block, text in parts:
            if not mentions.search(text):
                continue
            if _PROMPT_ARTIFACT.search(text):
                return None
            if (_CAPTION.match(text) and _SCORE_LABEL.search(text)
                    and shot[1] in _SHOT.findall(text)):
                reports.append((number, block, text))
    if len(reports) != 1:
        return None
    page, caption, text = reports[0]
    benchmark = mentions.search(text)[0]
    bbox = pymupdf.Rect(caption[:4])
    for block in pages[page - 1][1]:
        if (0 <= caption[1] - block[3] <= 68 and caption[0] <= block[0] and block[2] <= caption[2]
                and shot[1] in _SHOT.findall(block[4]) and "%" in block[4]):
            bbox |= pymupdf.Rect(block[:4])
    answer = f"Đoạn báo kết quả {benchmark} {shot[1]}-shot chưa cung cấp nguyên văn prompt"
    if int(shot[1]) > 0 and re.search(r"thứ tự|in order|example order|ordered examples", question, re.I):
        answer += " và thứ tự các ví dụ minh họa"
    answer += f" [Trang {page}]."
    return answer, {"page": page, "bbox": list(bbox)}
