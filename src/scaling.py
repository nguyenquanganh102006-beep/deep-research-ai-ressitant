"""Count calibration coefficients from their definitions in a PDF."""

import re
import unicodedata
from pathlib import Path

import pymupdf


_MODES = {
    "matrix scaling": r"matrix scaling|hiệu chỉnh ma trận",
    "vector scaling": r"vector scaling|hiệu chỉnh véc[- ]tơ|hiệu chỉnh vector",
    "temperature scaling": r"temperature scaling|hiệu chỉnh nhiệt độ",
}
_REQUEST = re.compile(r"\b(?:how many|number of|count|bao nhiêu|số lượng)\b", re.I)
_UNIT = re.compile(r"\b(?:entries|weights?|parameters?|coefficients?|factors?|phần tử|tham số|hệ số)\b", re.I)
_OTHER_REQUEST = re.compile(
    r"\b(?:why|explain|justify|derive|prove|compute the ratio|difference|complexity|nonzero|non-zero|symmetric|"
    r"(?:including|counting|with|plus|add)\s+(?:(?:all|the|any)\s+)?bias|bias-corrected|no-bias|"
    r"vì sao|tại sao|giải thích|chứng minh|chênh lệch|độ phức tạp|khác 0|đối xứng|tính cả (?:hệ số )?bias)\b",
    re.I,
)
_EXCLUDED_BIAS = re.compile(
    r"\b(?:ignoring|excluding|without|ignore|exclude|omit|bỏ qua|không tính|loại bỏ)\s+"
    r"(?:(?:all|any|the|các|mọi|tham số|hệ số)\s+)*(?:bias(?:es)?|intercepts?|hệ số chặn)\b",
    re.I,
)
_BIAS = re.compile(r"\b(?:bias(?:es)?|intercepts?|hệ số chặn)\b", re.I)
_SCALING_ONLY = re.compile(r"\b(?:scaling (?:parameters?|coefficients?|factors?)|hệ số (?:co giãn|tỉ lệ|tỷ lệ))\b", re.I)
_CLASSES = re.compile(
    r"\bK\s*=\s*([1-9]\d{0,8})\b(?![.,]\d)|(?<![\w.+−-])([1-9]\d{0,8})\s+(?:class(?:es)?|lớp)\b", re.I
)
_DIAGONAL = re.compile(
    r"\bvector scaling\b[^.]{0,100}?\b(?:W|weight matrix)\s+(?:is|to be)\s+"
    r"(?:restricted\s+to\s+be\s+)?(?:a\s+)?diagonal\s+matrix\b", re.I,
)
_PER_CLASS = re.compile(
    r"\bvector scaling\b[^.]{0,125}?\b(?:a different|a separate|one) scaling (?:parameter|factor)\b"
    r"[^.]{0,70}?\b(?:for each|per) class\b",
    re.I,
)
_LINEAR_MAP = re.compile(
    r"\bmatrix scaling (?:applies|uses) a linear transformation\s+W\s*[a-z][\w()]{0,7}\s*\+\s*b\s+to (?:the )?logits\b",
    re.I,
)
_QUADRATIC = re.compile(r"\bmatrix scaling grows quadratically with the number of classes\b", re.I)
_OTHER_MATRIX_STRUCTURE = re.compile(r"\b(?:symmetric|triangular|low[- ]rank|sparse|block[- ]diagonal)\b", re.I)
_SINGLE_TEMPERATURE = re.compile(
    r"\btemperature scaling\b[^.]{0,100}?\b(?:a single scalar parameter|a single[- ]parameter variant|one scalar parameter)\b",
    re.I,
)


def calculate_scaling_counts(question: str, pdf_path: Path) -> tuple[str, dict] | None:
    """Use the paper's scaling definitions and an explicit class count."""
    if not _REQUEST.search(question) or not _UNIT.search(question) or _OTHER_REQUEST.search(question):
        return None
    excludes_bias = bool(_EXCLUDED_BIAS.search(question))
    weights_only = excludes_bias or (_SCALING_ONLY.search(question) and not _BIAS.search(question))
    if question.count("?") > 1 or not weights_only:
        return None
    counts = {int(symbol or words) for symbol, words in _CLASSES.findall(question)}
    mentioned = [(re.search(rf"\b(?:{pattern})\b", question, re.I), mode) for mode, pattern in _MODES.items()]
    modes = [mode for _, mode in sorted((match.start(), mode) for match, mode in mentioned if match)]
    if len(counts) != 1 or not modes:
        return None
    classes = counts.pop()
    definitions = _scaling_definitions(pdf_path, modes)
    if definitions is None:
        return None

    values = {"matrix scaling": f"{classes}² = {classes * classes}", "vector scaling": str(classes),
              "temperature scaling": "1"}
    shapes = {"matrix scaling": "ma trận đầy đủ", "vector scaling": "ma trận đường chéo, mỗi lớp một hệ số",
              "temperature scaling": "dùng chung cho các lớp"}
    clauses = []
    regions = []
    for mode in modes:
        page, bbox = definitions[mode]
        nearby = next((region for region in regions if region["page"] == page
                       and abs(region["bbox"][0] - bbox.x0) <= 12
                       and max(region["bbox"][1] - bbox.y1, bbox.y0 - region["bbox"][3]) <= 40), None)
        if nearby:
            nearby["bbox"] = list(pymupdf.Rect(nearby["bbox"]) | bbox)
        else:
            regions.append({"page": page, "bbox": list(bbox)})
        clauses.append(f"{mode.capitalize()} có {values[mode]} hệ số ({shapes[mode]}) [Trang {page}].")
    return " ".join(clauses), {**regions[0], "regions": regions, "label": "Định nghĩa hệ số hiệu chuẩn"}


def _scaling_definitions(pdf_path, modes):
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    found = {mode: [] for mode in modes}
    with pymupdf.open(pdf_path) as document:
        for number, page in enumerate(document, 1):
            rows = [(pymupdf.Rect(block[:4]), _block_text(block[4])) for block in page.get_text("blocks", flags=flags)]
            for box, text in rows:
                if "temperature scaling" in found and _SINGLE_TEMPERATURE.search(text):
                    found["temperature scaling"].append((number, box))
                diagonal = _DIAGONAL.search(text)
                if "vector scaling" in found and (diagonal or _PER_CLASS.search(text)):
                    found["vector scaling"].append((number, box))
                if "matrix scaling" in found and diagonal and _QUADRATIC.search(text):
                    maps = [other for other, detail in rows if abs(other.x0 - box.x0) <= 12
                            and 0 <= box.y0 - other.y1 <= 100 and _LINEAR_MAP.search(detail)]
                    if len(maps) == 1:
                        area = box | maps[0]
                        if _OTHER_MATRIX_STRUCTURE.search(page.get_text(clip=area)):
                            return None
                        found["matrix scaling"].append((number, area))
    if any(len(options) != 1 for options in found.values()):
        return None
    return {mode: options[0] for mode, options in found.items()}


def _block_text(text):
    normalized = unicodedata.normalize("NFKC", text)
    return " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", normalized).split())
