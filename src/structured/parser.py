"""Adapt V7 Markdown pages to sections and exact page-local E5 windows."""
from functools import lru_cache
from hashlib import sha256
import re
from uuid import NAMESPACE_URL, uuid5

from config import EMBEDDING_MODEL
from src.chunker import _classify, _split_markdown_blocks

_RULES = {
    "ABSTRACT": r"abstract|summary",
    "INTRODUCTION": r"introduction|motivation",
    "RELATED_WORK": r"related works?|background|previous works?|literature review",
    "METHOD": r"method(?:s|ology)?|approach|framework|architecture|proposed (?:method|model)",
    "EXPERIMENT": r"experiments?|experimental (?:setup|evaluation|results)|implementation details|training setup",
    "RESULT": r"results?|evaluation(?: results)?|ablation(?: results?| study)?",
    "DISCUSSION": r"discussion|analysis",
    "LIMITATION": r"limitations?|failure cases|threats to validity",
    "CONCLUSION": r"conclusions?|future work",
    "REFERENCES": r"references|bibliography",
}
_MARK = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
_NUMBER = re.compile(r"^(\d+(?:\.\d+)*|[IVX]+|[A-Z])[.:)]?\s+")
_BOUNDARY = re.compile(r"\n\n+|(?<=[.!?])\s+")
_TABLE = re.compile(r"(?m)^\s*\|.*\|.*\|")


def section_type(heading, parent="OTHER"):
    text = _NUMBER.sub("", heading).strip(" .:*_").casefold()
    if re.match(r"(?:appendix|acknowledg)\w*", text):
        return "OTHER"
    for label, pattern in _RULES.items():
        if re.match(f"(?:{pattern})\\b", text):
            return label
    return parent


def heading_of(line):
    line = line.strip()
    if not line or len(line) > 190:
        return None
    mark = _MARK.match(line)
    # PyMuPDF4LLM sometimes wraps each word separately, e.g.
    # **1** **INTRODUCTION**. Only remove formatting around whole words.
    raw = mark[2] if mark else line
    heading = re.sub(r"(?<!\S)(\*\*|__)(.+?)\1(?=\s|$)", r"\2", raw).strip("*_ ")
    numbered = _NUMBER.match(heading)
    known = any(re.fullmatch(rule, _NUMBER.sub("", heading).strip(" "), re.I)
                for rule in _RULES.values()) if len(heading) <= 50 else False
    # Plain-text headings are accepted conservatively; addresses, equation
    # labels and numbered bibliography lines often start with a number too.
    plausible = (numbered and re.match(r"^(?:[1-9]\d?(?:\.\d{1,2})*\.?|[A-Z]\.|[IVX]+\.)\s", heading)
                 and re.fullmatch(r"[\w ()/:&’'–-]{3,72}", heading[numbered.end():])
                 and heading[numbered.end():][:1].isupper()
                 and not re.search(r"\b(?:we|is|are|was|were|with the|of technology)\b",heading,re.I))
    if len(heading)<2 or not (mark or known or plausible):
        return None
    if numbered:
        level = 1 + numbered[1].count(".")
        if re.match(r"^[A-Z]\.\s+",heading) and not re.match(r"^[IVX]\.",heading):
            level = 2
        return level, heading
    return (1 if known else len(mark[1])), heading


@lru_cache(maxsize=1)
def tokenizer():
    from tokenizers import Tokenizer
    from huggingface_hub import try_to_load_from_cache
    filename = try_to_load_from_cache(EMBEDDING_MODEL, "tokenizer.json")
    if not isinstance(filename, str):
        raise RuntimeError("E5_TOKENIZER_MISSING")
    tok = Tokenizer.from_file(filename)
    tok.no_truncation()
    tok.no_padding()
    return tok


def content_type(text):
    if _TABLE.search(text):
        return "TABLE"
    if re.search(r"(?im)^\s*\**(?:algorithm|pseudocode)\s+\d+",text):
        return "ALGORITHM"
    return _classify(text).upper()


def windows(text, budget, tok):
    """Prefer paragraph/sentence breaks and avoid cuts inside a recognized block."""
    encoding = tok.encode(text, add_special_tokens=False)
    offsets = encoding.offsets
    if not offsets:
        return
    if len(offsets) <= budget:
        yield 0,len(text),len(offsets)
        return
    protected = []
    cursor = 0
    for block in _split_markdown_blocks(text):
        pos = text.find(block,cursor)
        if pos >= 0:
            cursor = pos + len(block)
            if content_type(block) != "TEXT":
                protected.append((pos,cursor))
    i = 0
    while i < len(offsets):
        start = 0 if not i else offsets[i][0]
        end = len(text)
        stop = i + budget
        if stop < len(offsets):
            end = offsets[stop-1][1]
            low = offsets[i + budget//2][0]
            cuts = [m.end() for m in _BOUNDARY.finditer(text, low, end)]
            if cuts:
                end = cuts[-1]
            for left,right in protected:
                if left < end < right and left >= low:
                    end = left
            while stop > i + 1 and offsets[stop-1][1] > end:
                stop -= 1
        part = text[start:end]
        if part.strip():
            count = len(tok.encode(part, add_special_tokens=False).ids)
            if count:
                yield start,end,count
        if end == len(text):
            break
        nxt = max(i+1, stop-56)
        for left,right in protected:
            if left < offsets[nxt][0] < right and right <= end:
                nxt = stop
        i = nxt


def structure(pages, pid, revision, tok=None):
    tok = tok or tokenizer()
    sections, chunks, stack, spans = [], [], [], []
    current = None

    def begin(depth, heading, page):
        while stack and stack[-1][0] >= depth:
            stack.pop()
        parent = stack[-1][1] if stack else {}
        order = len(sections)
        path = " > ".join(filter(None, (parent.get("heading_path"),heading)))
        sid = uuid5(NAMESPACE_URL, f"{pid}/{revision}/section/{order}/{path}")
        section = dict(section_id=sid,paper_id=pid,revision=revision,heading=heading,heading_path=path,
                       section_order=order,parent_section_id=parent.get("section_id"),
                       section_type=section_type(heading,parent.get("section_type","OTHER")),
                       page_start=page,page_end=page,content="")
        if heading:
            stack.append((depth,section))
        sections.append(section)
        return section

    def append(page, start, end, text):
        nonlocal current
        if not text[start:end].strip():
            return
        if current is None:
            current = begin(0,"",page)
        current["page_end"] = page
        if current["content"]:
            current["content"] += "\n\n"
        body = text[start:end]
        current["content"] += body
        spans.append((current,page,start,body))

    for row in pages:
        page = row["page_number"]
        text = row["markdown"].replace("\x00","\ufffd")
        start = pos = 0
        fence = None
        for line in text.splitlines(keepends=True):
            token = line.lstrip()[:3]
            if token in ("~~~",chr(96)*3):
                fence = None if fence == token else fence or token
            found = heading_of(line) if not fence else None
            if found:
                append(page,start,pos,text)
                current = begin(*found,page)
                start = pos + len(line)
            pos += len(line)
        append(page,start,len(text),text)
    orders = {}
    budgets = {}
    for section,page,offset,body in spans:
        sid = section["section_id"]
        if sid not in budgets:
            extra = len(tok.encode("passage: " + section["heading_path"]).ids)
            budgets[sid] = min(440,max(140,504-extra))
        for lo,hi,count in windows(body,budgets[sid],tok):
            text = body[lo:hi]
            index = orders.get(sid,0)
            orders[sid] = index+1
            locator = dict(page=page,offset_start=offset+lo,offset_end=offset+hi,
                           block_start=offset,block_end=offset+len(body),format="page_markdown")
            chunks.append(dict(section_id=sid,chunk_id=uuid5(sid,str(index)),chunk_order=index,
                content=text,content_type=content_type(text),token_count=count,page_start=page,page_end=page,
                source_locator=locator,content_hash=sha256(text.encode()).hexdigest()))
    if not chunks:
        raise ValueError("NO_TEXT")
    return sections,chunks
