"""Select connected operations from a bounded pseudocode procedure."""

import re


_TWO_ASSIGNMENTS = re.compile(r"\b(?:(?:hai|2) (?:phép )?gán|(?:two|2) assignments)\b", re.I)
_PARAMETER_PAIR = re.compile(
    r"(?<!\w)`?([A-Za-z])`?\s+(?:và|and)\s+`?([A-Za-z])`?(?!\w)", re.I
)
_AFTER_COLLECTION = re.compile(
    r"\b(?:after (?:collecting|gathering)|sau khi thu(?: thập| gom)?)"
    r"\s+(?:(?:the|các|những)\s+)?([a-z][a-z_]{2,})\b", re.I
)
_ROUTINE_QUERY = re.compile(r"\b(?:thủ tục nào|hàm nào|which (?:routine|function|procedure))\b", re.I)
_ASSIGNMENT = re.compile(r"(?P<target>[^\W\d]\w*[′']?)\s*(?:=|←)\s*(?P<value>.+)")
_CALL = re.compile(r"[^\W\d]\w*\s*\((?P<args>[^()]*)\)")
_RETURN = re.compile(r"return\s+(\w+)", re.I)
_APPEND = re.compile(r"(?:append|add)\s+(\w+)\s+to\s+(\w+)", re.I)
_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})


def operation_request(question):
    if question.count("?") > 1:
        return None
    pairs = _PARAMETER_PAIR.findall(question)
    if _TWO_ASSIGNMENTS.search(question) and len(pairs) == 1 and len(set(pairs[0])) == 2:
        return "assignments", set(pairs[0])
    collection = _AFTER_COLLECTION.search(question)
    if collection and _ROUTINE_QUERY.search(question):
        return "collection_result", {collection[1].casefold()}
    return None


def select_operation_lines(body, request):
    """Return the unique pair of source lines with the requested relationship."""
    kind, terms = request
    rows = [line.strip().translate(_LIGATURES) for line in body]
    indents = [len(line) - len(line.lstrip()) for line in body]
    candidates = []
    for index, (line, following) in enumerate(zip(rows, rows[1:])):
        assignment = _ASSIGNMENT.fullmatch(line)
        if not assignment or not (call := _CALL.fullmatch(assignment["value"])):
            continue
        args = {arg.strip() for arg in call["args"].split(",")}
        target = assignment["target"]
        if kind == "assignments":
            next_assignment = _ASSIGNMENT.fullmatch(following)
            if (indents[index] == indents[index + 1] and terms <= args
                    and next_assignment and target != next_assignment["target"]
                    and target in re.findall(r"[^\W\d]\w*[′']?", next_assignment["value"])):
                candidates.append(index)
        elif (index and indents[index] == indents[index + 1] and indents[index - 1] >= indents[index]
              and (returned := _RETURN.fullmatch(following)) and returned[1] == target):
            appended = _APPEND.fullmatch(rows[index - 1])
            if appended and appended[2] in args and (terms & {name.casefold() for name in appended.groups()}):
                candidates.append(index)
    if len(candidates) != 1:
        return None
    first = candidates[0]
    return rows[first:first + 2], first
