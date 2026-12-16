"""Locate the PDF passage that describes a named dataset's use or composition."""

import re
import unicodedata
from pathlib import Path

import pymupdf


_DATASET = re.compile(r"\b(?:[A-Z]{2,}[–-]\d+[A-Za-z0-9-]*|[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+)\b")
_LICENSE = re.compile(r"\b(?:licen[cs]e|giấy phép|quyền sử dụng|usage rights)\b", re.I)
_SCOPE = re.compile(r"\b(?:PDF|paper|article|bài báo|tài liệu này)\b", re.I)
_LICENSE_TERM = re.compile(
    r"\b(?:licen[cs](?:e[ds]?|ing)|terms of use|usage rights|creative commons|public domain|CC[- ]BY|"
    r"CC0|ODC[- ]BY|ODbL|Apache[- ]2\.0|released under|distributed under|giấy phép|quyền sử dụng)\b", re.I,
)
_CAPTION = re.compile(r"^table\s+[a-z]?\d+(?:\.\d+)*\s*[:.|]", re.I)
_COMPOSITION = re.compile(r"\b(?:make[- ]?up|composition|subsets?|sampling proportion|disk size)\b", re.I)


def find_dataset_description(pdf_path: Path, question: str) -> tuple[str, dict] | None:
    """Give a scoped absence answer when the available PDF has a relevant, unique description."""
    names = set(_DATASET.findall(question))
    if len(names) != 1 or not _LICENSE.search(question) or not _SCOPE.search(question) or question.count("?") > 1:
        return None
    if not re.search(r"\b(?:which|what|does|license nào|giấy phép nào|quyền sử dụng nào|có nêu|có ghi)\b", question, re.I):
        return None
    name = names.pop()
    formatted_name = re.escape(name.replace("–", "-"))
    mention = re.compile(rf"(?<![\w-]){formatted_name}(?![\w-])", re.I)
    training = re.compile(
        rf"\b(?:we train\b(?:[^.!?]|\.(?=\d)){{0,190}}?\bon|(?:is|are|was|were) trained on)"
        rf"\s+(?:the\s+)?{formatted_name}(?![\w-])",
        re.I,
    )
    captions = []
    methods = []
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for page in document:
            blocks = page.get_text("blocks", flags=flags)
            normalized = [_clean(block[4]) for block in blocks]
            if _LICENSE_TERM.search(" ".join(normalized)):
                return None
            for block, text in zip(blocks, normalized):
                if not mention.search(text):
                    continue
                source = {"page": page.number + 1, "bbox": list(block[:4]), "label": "Mô tả dữ liệu trong PDF"}
                if _CAPTION.match(text) and _COMPOSITION.search(text):
                    captions.append(source)
                elif statement := training.search(text):
                    rectangles = page.search_for(statement[0], clip=pymupdf.Rect(block[:4]))
                    if rectangles:
                        box = pymupdf.Rect(rectangles[0])
                        for rect in rectangles[1:]:
                            box.include_rect(rect)
                        box.x0, box.x1 = block[0], block[2]
                        source["bbox"] = list(box)
                    methods.append(source)
    by_subset = re.search(r"\b(?:subset|tập con)\b", question, re.I)
    candidates = captions if by_subset else methods or captions
    if len(candidates) != 1:
        return None
    source = candidates[0]
    subject = f"Bảng mô tả thành phần của {name}" if source in captions else f"Đoạn mô tả việc huấn luyện trên {name}"
    target = " của từng tập con" if by_subset else " của dữ liệu"
    if re.search(r"\b(?:image[-– ]caption|ảnh và chú thích|cặp ảnh[-– ]văn bản)\b", question, re.I):
        target = " của các cặp ảnh và chú thích"
    return f"{subject} chưa nêu giấy phép{target} [Trang {source['page']}].", source


def _clean(raw: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", raw).replace("–", "-").split())
