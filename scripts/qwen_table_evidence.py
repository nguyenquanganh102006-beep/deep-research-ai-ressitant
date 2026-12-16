"""Format intact Markdown table rows with their column headings for E1."""
import re


_TABLE = re.compile(r"(?:^[ \t]*\|[^\n]*\|[ \t]*$\n?){3,}", re.MULTILINE)
_RULE = re.compile(r":?-{3,}:?")
_CAPTION = re.compile(r"^\s*[*_ ]*Table\s+[a-z]?\d+(?:\.\d+)*[.:]", re.IGNORECASE)
_MERGED_CELL = re.compile(r"<br\s*/?>", re.IGNORECASE)
_CUE = re.compile(r"\b(?:table|b\u1ea3ng)\b", re.IGNORECASE)


def _cells(line):
    return [value.strip() for value in re.split(r"(?<!\\)\|", line.strip()[1:-1])]


def _format_table(match):
    headers, rule, *rows = [_cells(line) for line in match.group().splitlines()]
    if _MERGED_CELL.search(match.group()):
        return match.group()
    width = len(headers)
    if (width < 2 or any(not h for h in headers[1:]) or
            len(set(headers[1:])) != width - 1 or len(rule) != width or
            not all(_RULE.fullmatch(cell) for cell in rule) or
            any(len(row) != width for row in rows)):
        return match.group()

    preceding = match.string[:match.start()].rstrip()
    following = match.string[match.end():].lstrip()
    caption = next((line for line in (
        preceding.rsplit("\n", 1)[-1], following.split("\n", 1)[0]
    ) if _CAPTION.match(line)), "")
    row_header = headers[0] or "Row"
    formatted = [
        " | ".join([caption, f"{row_header}: {row[0]}",
                    *(f"{heading}: {value}" for heading, value in zip(headers[1:], row[1:])
                      if value)]).lstrip(" |")
        for row in rows
    ]
    return "\n".join(formatted) + ("\n" if match.group().endswith("\n") else "")


def format_table_evidence(question, evidence):
    if not _CUE.search(question):
        return evidence
    return [dict(item, content=_TABLE.sub(_format_table, item["content"])) for item in evidence]
