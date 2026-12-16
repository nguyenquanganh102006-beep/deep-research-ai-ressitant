"""Bound absence statements to inspected evidence and log search coverage."""

import re

import pymupdf

SPECULATION = re.compile(
    r"[,;]\s*(?:(?:suggesting|implying)\s+(?:that\s+)?(?:it|they|this)\s+(?:may|might|could)\b|"
    r"(?:điều này|điều đó)\s+có thể\s+(?:là|ngụ ý|cho thấy)\b)",
    re.IGNORECASE,
)


def trim_inference(claim, regions):
    """Keep a standalone statement when an unquoted conjecture follows it."""
    text = claim["answer"]
    cut = SPECULATION.search(text)
    if not cut or not claim["sources"]:
        return claim
    head = text[: cut.start()].strip()
    if len(head.split()) < 5 or not re.search(
        r"\b(?:reports?|states?|shown|found|evaluated|was|were|không|chưa|xác nhận|cho biết)\b",
        head,
        re.IGNORECASE,
    ):
        return claim
    # Preserve hedges from the source. Only remove explicitly inferred tails
    # or conjectures attached to a negative statement.
    tail = text[cut.end() :]
    if not re.search(
        r"\b(?:inference|conjecture|speculation|not directly reported|không|chưa)\b",
        tail + " " + head,
        re.IGNORECASE,
    ):
        return claim
    quotes = [regions[i - 1].text for i in claim["sources"]]
    if any(
        SPECULATION.search(q)
        or re.search(r"\b(?:may|might|could|có thể)\b", q, re.IGNORECASE)
        for q in quotes
    ):
        return claim
    return {**claim, "answer": head.rstrip(".") + "."}


def scope_claims(claims, regions=None):
    result = []
    for c in claims:
        if regions and any(item["status"] == "missing" for item in claims):
            c = trim_inference(c, regions)
        if c["status"] != "missing":
            result.append(c)
            continue
        text = c["answer"]
        vietnamese = bool(
            re.search(r"[à-ỹđ]", text.casefold())
            and re.search(
                r"\b(?:không|có|trong|nêu|thiếu|chưa|được)\b", text, re.IGNORECASE
            )
        )
        if vietnamese:
            text = re.sub(
                r"\b(?:trong|theo) (?:toàn bộ )?(?:tài liệu|văn bản|bài báo|PDF)(?: này)?(?: được cung cấp| cung cấp)?\b",
                "trong phần đã kiểm tra",
                text,
                flags=re.IGNORECASE,
            )
            text = re.sub(
                r"^(?:tài liệu|văn bản|bài báo|PDF)(?: này)? (?=không|chưa)",
                "Phần đã kiểm tra ",
                text,
                flags=re.IGNORECASE,
            )
        else:
            text = re.sub(
                r"\b(?:the )?(?:document|paper|pdf|article) (?:does not|doesn't) ",
                "the checked excerpts do not ",
                text,
                flags=re.IGNORECASE,
            )
            text = re.sub(
                r"\bin (?:the )?(?:paper|document|article|pdf)\b",
                "in the checked excerpts",
                text,
                flags=re.IGNORECASE,
            )
        if text.startswith("the checked excerpts"):
            text = "T" + text[1:]
        result.append({**c, "answer": text})
    return result


def coverage(path, attempts):
    with pymupdf.open(path) as pdf:
        no_text = [p.number + 1 for p in pdf if not p.get_text().strip()]
        return {
            "total_pages": len(pdf),
            "pages_without_text": no_text,
            "attempts": attempts,
            "scope": "selected_excerpts",
        }
