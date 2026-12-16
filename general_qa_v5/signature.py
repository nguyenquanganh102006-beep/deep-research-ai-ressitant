"""Read explicit parameter labels in named pseudocode signatures only."""

import re
import unicodedata

HEADER = re.compile(
    r"(?m)^\s*(?:\d+[:.)]?\s+)?(?:(?:function|procedure|def)\s+)?([^\W\d]\w*)\s*\("
)
LABEL = re.compile(r"([^\W\d_][\w-]*(?:\s+[\w-]+){0,4})\s+([^\W\d]\w*['′]*)")
REQUEST = re.compile(
    r"(?:tham số|parameters?)\s+([\w′']+(?:\s*(?:,|\bvà\b|\band\b)\s*[\w′']+)*)",
    re.IGNORECASE,
)


def signatures(text):
    text = unicodedata.normalize("NFKC", text)
    for match in HEADER.finditer(text):
        depth = 1
        start = match.end()
        fields = []
        for i in range(start, min(len(text), start + 500)):
            c = text[i]
            if c == "(":
                depth += 1
            if c == ")":
                depth -= 1
            if (depth == 1 and c == ",") or depth == 0:
                fields.append(" ".join(text[start:i].split()))
                start = i + 1
            if depth == 0:
                yield match[1], fields
                break


def resolve_labels(question, regions):
    question = unicodedata.normalize("NFKC", question)
    if not re.search(
        r"gọi là gì|tên (?:của )?(?:các )?tham số|what are .+ called|names? of (?:the )?parameters?",
        question,
        re.IGNORECASE,
    ):
        return
    if len(re.findall(r"[?？]", question)) > 1 or re.search(
        r"gọi là gì\s+\w|called\s+\w", question, re.IGNORECASE
    ):
        return
    requests = REQUEST.findall(question)
    if len(requests) != 1 or re.search(
        r"\b(?:why|how|vì sao|tại sao|giải thích)\b", question, re.IGNORECASE
    ):
        return
    variables = re.split(
        r"\s*(?:,|\bvà\b|\band\b)\s*", requests[0], flags=re.IGNORECASE
    )
    choices = []
    for r in regions:
        if r.kind != "algorithm":
            continue
        for function, fields in signatures(r.text):
            if not re.search(
                r"\b" + re.escape(function) + r"\b", question, re.IGNORECASE
            ):
                continue
            labels = {}
            for field in fields:
                m = LABEL.fullmatch(field)
                if m:
                    labels.setdefault(m[2], []).append(m[1])
            if all(len(labels.get(v, [])) == 1 for v in variables):
                choices.append((r, tuple((v, labels[v][0]) for v in variables)))
    if len({answer for _, answer in choices}) == 1:
        return choices[0]
