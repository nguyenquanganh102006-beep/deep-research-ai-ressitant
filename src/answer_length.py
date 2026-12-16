"""Sentence budget for prose, keeping trailing citations attached."""
import re

MAX_SENTENCES = 7
_END = re.compile(r'[.!?…]+[”"’)]*(?:[ \t]*\[(?:Trang|Page|Nguồn) \d+\][.!?]?)*(?=\s|$)', re.I)


def sentences(text):
    start = 0
    protected = [(m.start(), m.end()) for m in re.finditer(
        r"\x60{3}.*?\x60{3}|\$\$.*?\$\$|\x60[^\x60\n]*\x60", text, re.S)]
    for m in _END.finditer(text):
        if any(a <= m.start() < b for a, b in protected):
            continue
        span = text[start:m.end()]
        if re.fullmatch(r"(?:\d+|[A-Z])\.", span.strip()):
            continue
        if re.search(r"\b(?:e\.g|i\.e|et al|Fig|Eq|Dr|Mr|Ms|Prof|vs)\.$", span, re.I):
            continue
        yield span
        start = m.end()
    if text[start:].strip():
        yield text[start:]


def limit_prose(text, maximum=MAX_SENTENCES):
    return "".join(list(sentences(text))[:maximum]).strip()
