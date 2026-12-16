"""Suppress unrelated numeric context for a single missing entity lookup."""

import re

NAME = r"[^\W\d_][\w.-]*"
NUMBER = r"(?<!\w)\d+(?:\.\d+)?(?!\w)"


def focus_missing(question, claims, regions):
    if len(claims) < 2 or re.search(
        r"\b(and|or|compare|versus|why|và|hoặc|so với|tại sao)\b|\d|[,;]",
        question,
        re.IGNORECASE,
    ):
        return claims
    targets = re.findall(
        rf"\b(?:for|of|under|của|cho)\s+(?:the\s+)?(?:model |configuration |method |cấu hình |mô hình |phương pháp )?({NAME})(?: configuration| model| method)?\s*\??$",
        question.strip(),
        re.IGNORECASE,
    )
    if len(targets) != 1:
        return claims
    target = targets[0]

    def mentions(text):
        return bool(
            re.search(rf"(?<![\w-]){re.escape(target)}(?![\w-])", text, re.IGNORECASE)
        )

    if not any(
        c["status"] == "missing" and c["sources"] and mentions(c["answer"])
        for c in claims
    ):
        return claims

    def unrelated(c):
        numbers = re.findall(NUMBER, c["answer"])
        if not numbers or c["status"] == "missing" or not c["sources"]:
            return False
        lines = [
            line for i in c["sources"] for line in regions[i - 1].text.splitlines()
        ]
        if not any(mentions(line) for line in lines):
            return False
        for n in numbers:
            matches = [line for line in lines if n in re.findall(NUMBER, line)]
            if not matches or any(
                mentions(line)
                or not re.search(
                    rf"\b(?:for|of|under|của|cho)\s+(?:the\s+)?{NAME}\s+(?:is|was|là|đạt)\s+{re.escape(n)}(?!\d)",
                    line,
                    re.IGNORECASE,
                )
                for line in matches
            ):
                return False
        return True

    return [c for c in claims if not unrelated(c)]
