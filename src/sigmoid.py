"""Evaluate the logistic sigmoid derivative using an explicit input and PDF source."""

import math
import re
import unicodedata
from pathlib import Path

import pymupdf


_SIGMOID = re.compile(r"\b(?:sigmoid|logistic)\b", re.I)
_EVALUATE = re.compile(r"\b(?:estimate|calculate|compute|evaluate|find|what is|tính|ước lượng|bao nhiêu)\b", re.I)
_OTHER_TASK = re.compile(
    r"\b(?:compare|prove|derive|plot|integrate|higher derivative|second derivative|assuming|instead|except|scaled|shifted|"
    r"reciprocal|logit of|inverse of|and (?:what|how|also|then|give|show|report)|"
    r"so sánh|chứng minh|vẽ|tích phân|bậc hai|giả sử|thay bằng|dịch chuyển|co giãn)\b", re.I,
)
_WHY = re.compile(r"\b(?:why|explain|tại sao|vì sao|giải thích)\b", re.I)
_SATURATION = re.compile(r"large[- ]magnitude|saturat|vanish|bão hòa|độ lớn|tiêu biến", re.I)
_NAME = r"[A-Za-zσ]"
_NUMBER = r"[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)"
_AT = re.compile(rf"(?<!\w)({_NAME})'\s*\(\s*({_NUMBER})\s*\)")
_LHS = rf"(?<!\w)(?P<name>{_NAME})\((?P<var>[a-z])\):?="
_EXPONENT = r"(?:exp\(-(?P=var)\)|e\^(?:\{-(?P=var)\}|-(?P=var)))"
_INLINE = re.compile(rf"{_LHS}1/\(1\+{_EXPONENT}\)")
_ASSIGNMENT = re.compile(rf"{_LHS}$")
_VANISH = re.compile(r"\bgradients?\b.{0,100}\bvanish(?:es|ing)?\b", re.I)
_SLOW = re.compile(r"\b(?:train(?:s|ing)? slowly|slow(?:s|ing)? down (?:the )?(?:training|convergence))\b", re.I)
_MATH_SPACING = re.compile(r"(?<=[({:='^*/+\-])\s+|\s+(?=[(){}:='^*/+\-])")


def _normalize(text):
    return unicodedata.normalize("NFKC", text).translate(str.maketrans({"′": "'", "’": "'", "−": "-"}))


def calculate_sigmoid_derivative(question: str, pdf_path: Path) -> tuple[str, dict] | None:
    """Use the stable logistic derivative and cite the printed definition or explanation."""
    q = _normalize(question).replace(r"\sigma", "σ").replace(r"\exp", "exp")
    if not _SIGMOID.search(q) or not _EVALUATE.search(q) or _OTHER_TASK.search(q):
        return None
    point = list(_AT.finditer(q))
    if len(point) != 1:
        return None
    name, number = point[0].groups()
    explanation = _WHY.search(q)
    if q.count("?") > 1 + bool(explanation) or explanation and not _SATURATION.search(q[explanation.start():]):
        return None

    remainder = q[:point[0].start()] + q[point[0].end():]
    compact = _MATH_SPACING.sub("", remainder)
    stated = list(_INLINE.finditer(compact))
    if len(stated) > 1 or stated and stated[0]["name"] != name:
        return None
    if stated:
        compact = compact[:stated[0].start()] + compact[stated[0].end():]
    reference = re.escape(name)
    derivative = rf"(?<!\w){reference}'\(([a-z])\)={reference}\(\1\)\*?\(1-{reference}\(\1\)\)"
    compact = re.sub(derivative, "", compact, count=1)
    if re.search(r"[\d=^*/+<>]", compact):
        return None

    x = float(number.replace(",", "."))
    tail = math.exp(-abs(x))
    if tail == 0:
        return None
    source = _sigmoid_source(pdf_path, explain=bool(explanation), symbol=None if stated else name)
    if source is None:
        return None
    value = tail / (1 + tail) ** 2
    x_text = number.replace(",", ".")
    mantissa, scientific, exponent = f"{value:.6g}".partition("e")
    slope = rf"{mantissa}\times 10^{{{int(exponent)}}}" if scientific else mantissa
    answer = rf"${name}'({x_text})={name}({x_text})(1-{name}({x_text}))\approx {slope}$"
    if explanation:
        answer += ", và khi độ lớn của đầu vào tăng, đạo hàm tiến về 0 nên gradient truyền ngược có thể tiêu biến và quá trình học chậm lại"
    return f"{answer} [Trang {source['page']}].", source


def _sigmoid_source(pdf_path, *, explain, symbol):
    sources = []
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for page in document:
            for block in page.get_text("dict", flags=flags)["blocks"]:
                lines = [
                    (pymupdf.Rect(line["bbox"]), _normalize("".join(span["text"] for span in line["spans"])))
                    for line in block.get("lines", []) if line["dir"] == (1.0, 0.0)
                ]
                for i, (box, text) in enumerate(lines):
                    compact = _MATH_SPACING.sub("", text.strip())
                    end = i + 1
                    definition = _INLINE.search(compact)
                    if definition:
                        if not re.match(r"\s*(?:[.,;]|$)", compact[definition.end():]):
                            continue
                    else:
                        definition = _ASSIGNMENT.search(compact)
                        if not definition or not _printed_fraction(lines[i:i + 3], definition["var"]):
                            continue
                        end = i + 3
                    if symbol and definition["name"] != symbol:
                        continue
                    if explain:
                        stop = _saturation_end(lines, end - 1, definition["name"], definition["var"])
                        if stop is None:
                            continue
                        end = stop
                    region = pymupdf.Rect(box)
                    for row_box, _ in lines[i + 1:end]:
                        region |= row_box
                    bounds = pymupdf.Rect(region.x0 - 2, region.y0 - 2, region.x1 + 2, region.y1 + 2) & page.rect
                    sources.append({"page": page.number + 1, "bbox": list(bounds)})
    return sources[0] if len(sources) == 1 else None


def _printed_fraction(lines, variable):
    if len(lines) != 3:
        return False
    (label, _), (numerator, top), (denominator, bottom) = lines
    expression = re.sub(r"\s+", "", bottom)
    return bool(
        top.strip() == "1" and label.x1 <= denominator.x0 + 2
        and denominator.x0 <= numerator.x0 < numerator.x1 <= denominator.x1
        and abs(label.y0 - denominator.y0) <= 4 and numerator.y1 < denominator.y1
        and re.match(rf"1\+exp\(-{variable}\)(?:[.,](?!\d)|$)", expression)
    )


def _saturation_end(lines, start, name, variable):
    limit = re.compile(rf"\bas\s*\|{variable}\|\s+increases,?\s+{name}'\({variable}\)\s+tends to zero\b", re.I)
    paragraph = ""
    for i, (_, value) in enumerate(lines[start:start + 12], start=start):
        if paragraph.endswith("-") and value and value[0].islower():
            paragraph = paragraph[:-1] + value
        else:
            paragraph += " " + value
        if limit.search(paragraph) and _VANISH.search(paragraph) and _SLOW.search(paragraph):
            return i + 1
    return None
