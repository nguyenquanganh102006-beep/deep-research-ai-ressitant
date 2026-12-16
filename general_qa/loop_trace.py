"""Bounded arithmetic over a closed set of visible pseudocode statements."""

import operator
import re

NAME = r"[A-Za-z][A-Za-z0-9_]{0,31}"
ATOM = rf"(?:{NAME}|-?[0-9]{{1,9}})"
MATH = {"+": operator.add, "-": operator.sub, "*": operator.mul}
TEST = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "==": operator.eq,
    "!=": operator.ne,
}


def simulate(text):
    if len(text) > 2400:
        return None
    lines = [
        s.strip()
        .replace("←", "<-")
        .replace("≤", "<=")
        .replace("≥", ">=")
        .replace("×", "*")
        for s in text.splitlines()
        if s.strip()
    ]
    if (
        len(lines) < 4
        or len(lines) > 40
        or not re.fullmatch(r"Algorithm\s+\d+(?:\s*:.*)?", lines[0], re.IGNORECASE)
    ):
        return None
    output = re.fullmatch(rf"return\s+({NAME})", lines[-1], re.IGNORECASE)
    if not output:
        return None
    root = []
    blocks = [("root", root)]
    for line in lines[1:-1]:
        body = blocks[-1][1]
        if m := re.fullmatch(
            rf"for ({NAME}) = ({ATOM}) to ({ATOM}) do", line, re.IGNORECASE
        ):
            child = []
            body.append(("for", m.groups(), child))
            blocks.append(("for", child))
        elif m := re.fullmatch(
            rf"if ({ATOM})\s*(<=|>=|==|!=|<|>)\s*({ATOM}) then", line, re.IGNORECASE
        ):
            child = []
            body.append(("if", m.groups(), child))
            blocks.append(("if", child))
        elif m := re.fullmatch(
            rf"(?:record|print|emit|log)\s+({ATOM})", line, re.IGNORECASE
        ):
            # Observe one scalar without assigning it or evaluating expressions.
            body.append(("observe", m.groups(), line))
        elif line.lower() in ("end if", "end for"):
            if not body or blocks.pop()[0] != line.lower()[4:]:
                return None
        elif m := re.fullmatch(
            rf"(?:Input:\s*)?({NAME})\s*(?:<-|:=|=)\s*({ATOM})(?:\s*([+*-])\s*({ATOM}))?",
            line,
            re.IGNORECASE,
        ):
            body.append(("set", m.groups(), line))
        else:
            return None
    if len(blocks) != 1:
        return None
    state = {}
    history = []
    budget = 128

    def value(token):
        return int(token) if re.fullmatch("-?[0-9]+", token) else state[token]

    def walk(nodes, indices):
        nonlocal budget
        for kind, args, detail in nodes:
            budget -= 1
            if budget < 0:
                raise ValueError
            if kind == "for":
                name, lo, hi = args
                start, stop = value(lo), value(hi)
                if name in state or stop - start > 31:
                    raise ValueError
                for i in range(start, stop + 1):
                    state[name] = i
                    walk(detail, indices + (f"{name}={i}",))
                state.pop(name, None)
            elif kind == "if":
                lhs, op, rhs = args
                if TEST[op](value(lhs), value(rhs)):
                    walk(detail, indices)
            elif kind == "observe":
                history.append(
                    {"iteration": indices, "source": detail, "value": value(args[0])}
                )
            else:
                name, a, op, b = args
                if any(t.startswith(name + "=") for t in indices):
                    raise ValueError
                result = value(a) if not op else MATH[op](value(a), value(b))
                if abs(result) > 10**12:
                    raise ValueError
                state[name] = result
                history.append(
                    {"iteration": indices, "source": detail, "value": result}
                )

    try:
        walk(root, ())
        return {"name": output[1], "value": state[output[1]], "steps": history}
    except KeyError as exc:
        return {"missing": exc.args[0], "steps": history}
    except ValueError:
        return None


def resolve(question, regions):
    # Explicit single-algorithm return queries only. Never substitute question values.
    anchors = re.findall(
        r"\b(?:algorithm|thuật toán)\s+(\d+)\b", question, re.IGNORECASE
    )
    if len(anchors) != 1:
        return None
    intent = re.search(
        r"\b(return(?:ed|s)?|output|trả về|đầu ra)\b", question, re.IGNORECASE
    )
    overrides = re.search(
        r"\b(if|suppose|assume|instead|would|nếu|giả sử|thay vì|why|why not|vì sao|tại sao|when|khi nào)\b|[=<>\d]",
        re.sub(
            r"\b(?:algorithm|thuật toán)\s+\d+\b", "", question, flags=re.IGNORECASE
        ),
        re.IGNORECASE,
    )
    if not intent or overrides:
        return None
    choices = [
        r
        for r in regions
        if r.kind == "algorithm"
        and re.match(rf"Algorithm\s+{anchors[0]}\b", r.text, re.IGNORECASE)
    ]
    if len(choices) != 1:
        return None
    region = choices[0]
    trace = simulate(region.text)
    if not trace:
        return None
    vi = "thuật toán" in question.lower()
    if "missing" in trace:
        msg = (
            "Chưa có giá trị ban đầu cho " if vi else "No initial value is given for "
        ) + trace["missing"]
    else:
        msg = ("Giá trị trả về là " if vi else "Return value is ") + str(trace["value"])
    for step in trace["steps"]:
        where = ", ".join(step["iteration"])
        msg += (
            "\n"
            + (where + " · " if where else "")
            + step["source"]
            + " → "
            + str(step["value"])
        )
    return region, trace, msg + f" [Trang {region.page}]"
