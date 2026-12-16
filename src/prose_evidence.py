"""Keep complete, query-matching prose paragraphs within the evidence budget."""

import re


_WORD = re.compile(r"[^\W_]+")
_STRUCTURED_REQUEST = re.compile(
    r"[=<>$\\\[\]]|\b(?:tables?|figures?|charts?|equations?|formulas?|algorithms?|pseudocode|"
    r"bảng|biểu đồ|hình|phương trình|công thức|thuật toán|mã giả)\b", re.I,
)
_CAPTION = re.compile(r"^(?:[*_# ]*)(?:table|figure|algorithm)\s+[A-Z]?\d", re.I)
_DEFINITION_REQUEST = re.compile(r"\b(?:what is|how (?:is|are)|defin\w*|là gì|định nghĩa)\b", re.I)
_ACRONYM = re.compile(r"\(([A-Z]{2,6})\)")
_DEFINITION_FORM = re.compile(r"\b(?:defined as|computed|calculated|measures?|refers to|is the)\b|=", re.I)
_STOP = {
    "about", "according", "also", "and", "are", "been", "change", "does", "from", "have", "into", "paper",
    "that", "the", "their", "then", "these", "they", "this", "those", "use", "used", "was", "were", "what",
    "when", "where", "which", "will", "with", "bao", "bài", "cho", "các", "của", "được", "khi", "một",
    "như", "những", "nào", "sao", "theo", "thế", "trong",
}


def prose_terms(question):
    """Use the printed technical terms already shared by the question and PDF."""
    if _STRUCTURED_REQUEST.search(question):
        return set()
    return _terms(question)


def is_prose(item):
    return item.get("type") == "text" and item.get("text_source") != "ocr"


def named_definitions(question):
    """Use only expanded abbreviations printed in a definition question."""
    if not _DEFINITION_REQUEST.search(question):
        return []
    names = []
    for match in _ACRONYM.finditer(question):
        words = question[:match.start()].split()[-len(match[1]):]
        if len(words) == len(match[1]) and "".join(w[0].upper() for w in words) == match[1]:
            names.append((" ".join(words), match[1]))
    return names


def focus_definitions(text, names):
    """Find the nearby definition, keeping the formulas immediately after it."""
    hits = []
    for name, acronym in names:
        phrase = r"\s+".join(re.escape(word) for word in name.split())
        hit = re.search(rf"\b{phrase}\s*\({re.escape(acronym)}\)", text, re.I)
        if hit and _DEFINITION_FORM.search(text[max(0, hit.start() - 140):hit.end() + 700]):
            hits.append(hit)
    if not hits:
        return None
    first = min(hit.start() for hit in hits)
    last = max(hit.end() for hit in hits)
    if last - first > 400:
        return None
    start = text.rfind("\n\n", max(0, first - 370), first)
    if start < 0:
        start = text.find("\n", max(0, first - 210), first)
    if start < 0:
        start = max(0, first - 120)
    end = min(len(text), last + 720)
    if end < len(text):
        boundary = text.rfind("\n", last, end)
        if boundary > last:
            end = boundary
    return len(hits), text[start:end].strip()


def _terms(text):
    terms = set()
    for word in _WORD.findall(text.casefold()):
        if len(word) < 3 or word.isdecimal() or word in _STOP:
            continue
        if word.isascii():
            if len(word) >= 7 and word.endswith("ing"):
                word = word[:-3]
            elif len(word) >= 5 and word.endswith("s") and not word.endswith("ss"):
                word = word[:-1]
        terms.add(word)
    return terms


def focus_prose(text, terms, limit, *, require_cut=True):
    """Find complete paragraphs that most directly match the question."""
    candidates = []
    for match in re.finditer(r"\S.*?(?=\n\s*\n|\Z)", text, re.S):
        paragraph = match.group().strip()
        if not 80 <= len(paragraph) <= limit or _CAPTION.match(paragraph):
            continue
        if paragraph.startswith(("#", "|", "```", "~~~")) or "\n|" in paragraph:
            continue
        score = len(terms & _terms(paragraph))
        if score >= 3:
            candidates.append((score, match.start(), paragraph))
    if not candidates:
        return None
    best_score = max(score for score, _, _ in candidates)
    best = [(start, paragraph) for score, start, paragraph in candidates if score == best_score]
    if require_cut:
        kept = len(text) if len(text) <= limit else text.rfind("\n", 0, limit)
        if all(start + len(paragraph) <= kept for start, paragraph in best):
            return None
    # Keep tied paragraphs together. The caller can preserve the normal text when they do not fit.
    focused = "\n\n".join(paragraph for _, paragraph in best)
    return focused if len(focused) <= limit else None
