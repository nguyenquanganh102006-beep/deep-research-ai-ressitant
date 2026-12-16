"""Local OCR for image-dominant pages with no native text beyond a folio."""

import hashlib
import math
import re
from collections import Counter
from pathlib import Path

import pymupdf


_FOLIO = re.compile(r"\s*(?:\d{1,5}\s*)?")
_LANGUAGES = re.compile(r"[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+)*")
_OCR_FAILURE = "OCR chưa đọc được trang scan. Kiểm tra thư mục tessdata và gói ngôn ngữ."
_QUESTION_FRAMING = {
    "author", "best", "can", "could", "did", "do", "does", "paper", "reported", "report",
    "study", "use", "used", "using", "was", "were", "which", "would",
}
_NUMERIC_ASSIGNMENT = re.compile(r"=\s*[+−-]?\d+(?:[.,]\d+)?")


def ocr_fingerprint(tessdata: str, language: str) -> dict:
    packs = {}
    for name in language.split("+") if _LANGUAGES.fullmatch(language) else []:
        try:
            packs[name] = hashlib.sha256((Path(tessdata) / f"{name}.traineddata").read_bytes()).hexdigest()
        except OSError:
            packs[name] = None
    return {"version": 3, "language": language, "packs": packs}


def scan_regions(blocks: list[dict]) -> list[dict]:
    """Preserve OCR text regions and separate columns when the gutter is clear."""
    rows = []
    for block in blocks:
        lines = []
        for line in block.get("lines", []):
            chars = [char for span in line["spans"] for char in span["chars"]]
            text = "".join(char["c"] for char in chars).strip()
            if text:
                lines.append((pymupdf.Rect(line["bbox"]), text, chars))
        if lines:
            rows.append(lines)
    if not rows:
        return []

    lines = [box for block in rows for box, _, _ in block]
    left_edge = min(box.x0 for box in lines)
    right_edge = max(box.x1 for box in lines)
    width = right_edge - left_edge
    middle = (left_edge + right_edge) / 2
    gutter = width * 0.008
    left = [box for box in lines if box.width >= width / 4 and box.x1 <= middle - gutter]
    right = [box for box in lines if box.width >= width / 4 and box.x0 >= middle + gutter]
    if min(len(left), len(right)) < 6:
        return [_region(block) for block in rows]
    body_top = max(min(box.y0 for box in column) for column in (left, right))
    body_bottom = min(max(box.y1 for box in column) for column in (left, right))
    if body_bottom - body_top < 0.3 * (max(box.y1 for box in lines) - min(box.y0 for box in lines)):
        return [_region(block) for block in rows]

    sections = {part: [] for part in ("heading", "left", "right", "footer")}
    for block in rows:
        groups = {part: [] for part in sections}
        for box, text, chars in block:
            y = (box.y0 + box.y1) / 2
            if y < body_top and box.x0 < middle < box.x1:
                groups["heading"].append((box, text, chars))
            elif y > body_bottom and box.x0 < middle < box.x1:
                groups["footer"].append((box, text, chars))
            elif box.x1 <= middle:
                groups["left"].append((box, text, chars))
            elif box.x0 >= middle:
                groups["right"].append((box, text, chars))
            else:
                # OCR sometimes emits a horizontal or vertical rule as a character in the gutter.
                printed = [char for char in chars if char["c"].strip() not in {"", "_", "|"}]
                if any(char["bbox"][0] < middle + gutter and char["bbox"][2] > middle - gutter for char in printed):
                    return [_region(block) for block in rows]
                for part, side in (("left", [c for c in chars if c["bbox"][2] <= middle]),
                                   ("right", [c for c in chars if c["bbox"][0] >= middle])):
                    if side:
                        fragment = (pymupdf.Rect(min(c["bbox"][0] for c in side), box.y0,
                                                 max(c["bbox"][2] for c in side), box.y1),
                                    "".join(c["c"] for c in side).strip(), side)
                        groups[part].append(fragment)
        for part, group in groups.items():
            if group:
                sections[part].append(_region(group))
    return [region for regions in sections.values() for region in sorted(regions, key=lambda item: item["bbox"][1])]


def _region(lines):
    bbox = pymupdf.Rect(lines[0][0])
    for box, _, _ in lines[1:]:
        bbox.include_rect(box)
    return {"text": "\n".join(text for _, text, _ in lines), "bbox": list(bbox)}


def focus_scan_region(question: str, evidence: list[dict], *, distinct_terms: bool = False) -> dict | None:
    """Select a clearly matched region from the already retrieved OCR chunks."""
    from src.retriever import tokenize

    def terms(text):
        return {word[:-1] if len(word) > 4 and word.endswith("s") else word
                for word in tokenize(text) if len(word) >= 3}

    query = terms(question)
    if len(query) < 2:
        return None
    candidates = []
    seen = set()
    for chunk in evidence:
        for region in chunk.get("ocr_regions", []):
            bbox = pymupdf.Rect(region["bbox"])
            key = (chunk["page_start"], region["text"], *bbox)
            if key in seen or not 20 <= len(region["text"]) <= 600 or not 0 < bbox.height <= 160 or bbox.width <= 0:
                continue
            seen.add(key)
            matched = query & terms(region["text"])
            candidates.append((matched, chunk, region))
    counts = Counter(term for matched, _, _ in candidates for term in matched)
    scored = sorted(
        ((sum(1 + math.log((len(candidates) + 1) / (counts[term] + 1)) for term in matched), i)
         for i, (matched, _, _) in enumerate(candidates) if len(matched) >= 2),
        reverse=True,
    )
    if not scored or len(scored) > 1 and scored[0][0] - scored[1][0] < 0.35:
        return None
    _, chunk, region = candidates[scored[0][1]]
    rect = pymupdf.Rect(region["bbox"])
    text = region["text"]
    if distinct_terms:
        # Casefold before tokenizing so a name such as EfficientNet is a single match.
        query_terms = terms(question.casefold()) - _QUESTION_FRAMING
        region_terms = terms(text.casefold())
        independent = query_terms & region_terms
        if "coefficient" in query_terms and "value" in region_terms and _NUMERIC_ASSIGNMENT.search(text):
            independent.add("coefficient")
        if len(independent) < 2:
            return None
    if text.endswith(":"):
        following = []
        for item in evidence:
            if item["page_start"] != chunk["page_start"]:
                continue
            for neighbor in item.get("ocr_regions", []):
                box = pymupdf.Rect(neighbor["bbox"])
                if 0 <= box.y0 - rect.y1 <= 18 and rect.x0 - 2 <= box.x0 < box.x1 <= rect.x1 + 2:
                    following.append((box, neighbor["text"]))
        if following:
            box, continuation = min(following, key=lambda item: item[0].y0)
            if len(text) + len(continuation) + 2 <= 600 and box.y1 - rect.y0 <= 160:
                rect.include_rect(box)
                text += "\n\n" + continuation
    return {**chunk, "content": text, "bbox": list(rect + (-4, -3, 4, 3))}


def recover_scanned_pages(pdf_path: Path, pages: list[dict], tessdata: str, language: str) -> None:
    candidates = [record for record in pages if _FOLIO.fullmatch(record["markdown"])]
    if not candidates:
        return
    model = ocr_fingerprint(tessdata, language)
    configured = bool(model["packs"]) and all(model["packs"].values())
    with pymupdf.open(pdf_path) as document:
        for record in candidates:
            page = document[record["page_number"] - 1]
            bounds = page.rect * page.derotation_matrix
            area = bounds.get_area()
            if area <= 0 or not any(
                (pymupdf.Rect(image["bbox"]) & bounds).get_area() >= area * 0.5
                for image in page.get_image_info()
            ):
                continue
            if not configured:
                record["ocr_failed"] = True
                record["parser_warning"].append(_OCR_FAILURE)
                continue
            dpi = min(200, max(1, int(72 * math.sqrt(5_000_000 / area))))
            try:
                textpage = page.get_textpage_ocr(language=language, dpi=dpi, full=True, tessdata=tessdata)
            except Exception:
                # MuPDF's OCR backend can report errors outside Python's built-in exception types.
                record["ocr_failed"] = True
                record["parser_warning"].append(_OCR_FAILURE)
                continue
            regions = scan_regions(page.get_text("rawdict", textpage=textpage)["blocks"])
            extracted = "\n\n".join(region["text"] for region in regions)
            if _FOLIO.fullmatch(extracted):
                record["parser_warning"].append("OCR không tìm thấy đoạn văn bản trên ảnh scan.")
                continue
            record["markdown"] = extracted
            record["text_source"] = "ocr"
            record["ocr_regions"] = regions
            record["ocr_words"] = [list(word[:5]) for word in page.get_text("words", textpage=textpage)]
            record["parser_warning"].append("Văn bản nhận dạng từ ảnh scan. Đối chiếu ký hiệu và số với PDF gốc.")
