"""Find a printed statement about execution order or a precomputation benefit."""

import re
import unicodedata

import pymupdf


_PHASE_SUBJECT = re.compile(r"\b(?:pha|giai đoạn|phases|stages) (?:của|of) (?:the )?([a-z][\w.-]{2,})\b", re.I)
_ORDER = re.compile(r"\b(?:thứ tự|tuần tự|order|sequence|sequentially)\b", re.I)
_CAUSAL_QUERY = re.compile(r"\b(?:why|vì sao|tại sao)\b", re.I)
_PREPARE = re.compile(r"\b(?:precomput\w*|preprocess\w*|tiền xử lý|tính trước)\b", re.I)
_BEFORE = re.compile(r"\b(?:trước khi|before)\b", re.I)
_RESULT = re.compile(r"\b(?:hence|thus|therefore|so that|allow\w*|enabl\w*|nhờ đó|do đó)\b", re.I)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[“\"]?[A-Z])")
_STOP = {"the", "and", "for", "with", "when", "using", "during"}
_STABILITY = re.compile(r"\buniform stability\b", re.I)
_STABILITY_DEFINITION = re.compile(r"\buniform stability\b[^.]{0,220}\breplacement of a single example\b[^.]*\.", re.I)
_STABILITY_LIMIT = re.compile(r"\b(?:solely|only) a property of the algorithm\b[^.]{0,220}\b(?:data|labels?)\b[^.]*\.", re.I)


def find_stability_explanation(pdf_path, question, evidence):
    """Keep the definition together with the paper's stated limitation."""
    if not (_STABILITY.search(question) and _CAUSAL_QUERY.search(question) and re.search(
        r"\b(?:generalization|generalisation|tổng quát hóa)\b", question, re.I,
    )):
        return None
    candidates = []
    with pymupdf.open(pdf_path) as document:
        for n in sorted({item["page_start"] for item in evidence}):
            if not 1 <= n <= document.page_count:
                continue
            page = document[n - 1]
            for block in page.get_text("blocks", flags=pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES):
                raw = unicodedata.normalize("NFKC", block[4])
                text = " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", raw).split())
                definition = _STABILITY_DEFINITION.search(text)
                if not definition or not (limit := _STABILITY_LIMIT.search(text, definition.end())):
                    continue
                if limit.start() - definition.end() > 35:
                    continue
                candidates.append({
                    "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-stability-definition",
                    "type": "text", "section": "Định nghĩa và giới hạn của độ ổn định",
                    "content": text[definition.start():limit.end()],
                    "bbox": list(block[:4]), "label": "Định nghĩa và giới hạn trong PDF",
                    "explanation": "stability_limitation",
                })
    return candidates[0] if len(candidates) == 1 else None


def find_procedure_explanation(pdf_path, question, evidence):
    """Limit the model to a unique full sentence addressing the requested relationship."""
    if question.count("?") > 1:
        return None
    phase = _PHASE_SUBJECT.search(question)
    if phase and _ORDER.search(question):
        name = re.escape(phase[1])
        subject = re.compile(rf"\b(?:phases|stages) of (?:the )?{name}\b", re.I)
        relation = _ORDER
        before_terms = set()
        kind = "phase_order"
    elif _CAUSAL_QUERY.search(question) and (before := _BEFORE.search(question)):
        if not _PREPARE.search(question[:before.start()]):
            return None
        before_terms = _technical_terms(question[before.end():])
        if not before_terms:
            return None
        subject = _PREPARE
        relation = _RESULT
        kind = "precomputation"
    else:
        return None

    candidates = []
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for n in sorted({item["page_start"] for item in evidence}):
            if not 1 <= n <= document.page_count:
                continue
            page = document[n - 1]
            for block in page.get_text("blocks", flags=flags):
                raw = unicodedata.normalize("NFKC", block[4])
                text = " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", raw).split())
                for sentence in _SENTENCE_BREAK.split(text):
                    if not 40 <= len(sentence) <= 700 or sentence[-1] not in ".!?":
                        continue
                    if not (anchor := subject.search(sentence)) or not (link := relation.search(sentence, anchor.end())):
                        continue
                    if before_terms and not before_terms.intersection(_technical_terms(sentence[link.end():])):
                        continue
                    box = _sentence_region(page, pymupdf.Rect(block[:4]), sentence)
                    candidates.append({
                        "page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-procedure-{kind}",
                        "type": "text", "section": "Mô tả thuật toán", "explanation": kind,
                        "content": sentence, "bbox": list(box), "label": "Mô tả thuật toán trong PDF",
                    })
    return candidates[0] if len(candidates) == 1 else None


def _sentence_region(page, block, sentence):
    # Use opening and closing words to locate the lines without depending
    # on the PDF's line breaks in the middle of the sentence.
    words = sentence.split()
    first = page.search_for(" ".join(words[:3]), clip=block)
    last = page.search_for(" ".join(words[-2:]), clip=block) or page.search_for(words[-1], clip=block)
    starts = {round(rect.y0, 1) for rect in first}
    ends = {round(rect.y1, 1) for rect in last}
    if len(starts) != 1 or len(ends) != 1 or first[0].y0 > last[0].y1:
        return block
    return pymupdf.Rect(block.x0, first[0].y0, block.x1, last[0].y1)


def _technical_terms(text):
    return {word for word in re.findall(r"[^\W\d_]{3,}", text.casefold()) if word.isascii()} - _STOP
