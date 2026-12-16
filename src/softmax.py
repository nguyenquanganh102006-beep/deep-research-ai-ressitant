"""Evaluate standard softmax from explicit question operands and a cited definition."""

import math
import re
from fractions import Fraction


_NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d{1,3})?"
_VALUE = rf"(?:ln\(\s*{_NUMBER}\s*\)|{_NUMBER})"
_ASSIGNMENT = re.compile(rf"([a-z][a-z0-9_]*\d)\s*=\s*({_VALUE})", re.I)
_LIST = re.compile(r"\blogits\s*(?:(?:are|là)\s*)?(?:=|:)?\s*\[([^\]]{1,400})\]", re.I)
_ASSIGNMENTS = re.compile(r"\blogits\s*(?:are|là|:)\s*([^!?]{1,400}?)(?=\.(?:\s|$)|[!?]|$)", re.I)
_DEFINITION = re.compile(r"\bsoftmax\s+(?:function|definition)\s*:", re.I)
_NORMALIZATION = re.compile(r"normaliz\w+|denominator|\bsum\b", re.I)
_MODIFIED = re.compile(
    r"temperature|nhiệt độ|mask|causal|top[- ]?k|log[- ]softmax|"
    r"rescal|scal(?:e|ed|ing)|chuẩn hóa lại|\bbias\b",
    re.I,
)
_OTHER_REQUEST = re.compile(
    r"\b(?:which|top|highest|largest|argmax|gradient|derivative|compare|"
    r"is it true|correct that|lớn nhất|cao nhất|đạo hàm|so sánh|lớp nào|"
    r"có đúng|đúng không)\b", re.I
)


def _question_values(question):
    listed = _LIST.search(question)
    if listed:
        values = [part.strip() for part in listed[1].split(",")]
    else:
        assigned = _ASSIGNMENTS.search(question)
        if not assigned:
            return None
        fields = re.split(r"\s*,\s*(?:and\s+|và\s+)?|\s+(?:and|và)\s+", assigned[1])
        pairs = [_ASSIGNMENT.fullmatch(field.strip()) for field in fields]
        if not all(pairs) or len({pair[1].casefold() for pair in pairs}) != len(pairs):
            return None
        values = [pair[2] for pair in pairs]
    return values if 2 <= len(values) <= 32 and all(re.fullmatch(_VALUE, item, re.I) for item in values) else None


def _weights(values):
    exact = []
    logs = []
    for value in values:
        if value.lower().startswith("ln("):
            weight = Fraction(value[3:-1].strip())
            if weight <= 0:
                return None
            exact.append(weight)
            logs.append(math.log(weight.numerator) - math.log(weight.denominator))
        else:
            logit = float(value)
            exact.append(Fraction(1) if logit == 0 else None)
            logs.append(logit)
    if not all(math.isfinite(x) for x in logs):
        return None
    if all(value is not None for value in exact):
        return exact
    return softmax_weights(logs)


def softmax_weights(logits, temperature=1):
    """Subtract the maximum before division and exponentiation, including for very large logits."""
    maximum = max(logits)
    return [math.exp(max(-750, (value - maximum) / temperature)) for value in logits]


def calculate_softmax(question, evidence):
    """Return an answer only for a plain request for the complete coefficient vector."""
    if (
        not re.search(r"\bsoftmax\b", question, re.I)
        or not re.search(r"\b(?:coefficients|probabilities|hệ số|xác suất)\b", question, re.I)
        or _MODIFIED.search(question)
        or _OTHER_REQUEST.search(question)
    ):
        return None
    values = _question_values(question)
    if not values:
        return None
    pages = set()
    for item in evidence:
        if item["page_start"] != item["page_end"]:
            continue
        text = item.get("content") or ""
        for marker in _DEFINITION.finditer(text):
            if (_NORMALIZATION.search(text[max(0, marker.start()-270):marker.start()])
                    and len(re.findall(r"\bexp\s*\(", text[marker.end():marker.end()+330])) >= 2):
                pages.add(item["page_start"])
    if len(pages) != 1:
        return None
    weights = _weights(values)
    if weights is None:
        return None
    total = sum(weights)
    coefficients = [weight / total for weight in weights]
    assert math.isclose(math.fsum(coefficients), 1)
    page = pages.pop()
    if isinstance(total, Fraction) and max(c.denominator.bit_length() for c in coefficients) <= 40:
        expression = " + ".join(str(weight) for weight in weights)
        formatted = ", ".join(str(coefficient) for coefficient in coefficients)
        result = f"Tổng các giá trị mũ là {expression} = {total}, nên các hệ số lần lượt là {formatted}."
    else:
        formatted = ", ".join(f"{coefficient:.8g}" for coefficient in coefficients)
        result = f"Chuẩn hóa bằng softmax cho các hệ số lần lượt xấp xỉ {formatted}."
    return f"{result} [Trang {page}]", page
