"""Extract visible pseudocode statements and conservative lexical dependencies."""

import re
import unicodedata
from dataclasses import dataclass

TOKEN = re.compile(r"[^\W\d]\w*['′]*")
BLOCK = re.compile(
    r"^(for(?:\s*each)?|while|repeat|if|else|until|return|output|end)\b", re.IGNORECASE
)
ASSIGN = re.compile(r"^([^\W\d]\w*['′]*)\s*(?:←|:=|=(?!=))\s*(.+)")


@dataclass(frozen=True)
class Step:
    index: int
    text: str
    kind: str
    defines: str | None
    reads: tuple
    parents: tuple
    dependencies: tuple


def analyze(lines):
    """Indices are internal, never printed line numbers. Retain original text."""
    stack = []
    steps = []
    definitions = {}
    for raw in lines:
        line = unicodedata.normalize("NFKC", raw.expandtabs(4))
        indent = len(line) - len(line.lstrip())
        body = re.sub(r"^\s*\d+[.:)]?\s+", "", line).strip()
        if not body:
            continue
        while stack and indent <= stack[-1][0]:
            stack.pop()
        block = BLOCK.match(body)
        assignment = ASSIGN.match(body)
        kind = (
            block[1].lower().replace(" ", "")
            if block
            else "assignment"
            if assignment
            else "statement"
        )
        target = assignment[1] if assignment else None
        expr = assignment[2] if assignment else body[block.end() :] if block else body
        reads = tuple(dict.fromkeys(TOKEN.findall(expr)))
        deps = tuple(sorted({definitions[v] for v in reads if v in definitions}))
        step = Step(
            len(steps), raw, kind, target, reads, tuple(i for _, i in stack), deps
        )
        steps.append(step)
        if target:
            definitions[target] = step.index
        if kind in ("if", "else", "for", "foreach", "while", "repeat"):
            stack.append((indent, step.index))
    return steps


def trace(steps, target):
    """Potential dependencies, not proof a conditional branch executed."""
    pending = [target]
    seen = set()
    while pending:
        i = pending.pop()
        if not 0 <= i < len(steps):
            raise ValueError("invalid step")
        if i not in seen:
            seen.add(i)
            pending.extend(steps[i].dependencies)
            pending.extend(steps[i].parents)
    return [steps[i] for i in sorted(seen)]
