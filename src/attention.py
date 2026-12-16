"""Calculate graph attention quantities from operands and matching PDF rules."""

import re
import unicodedata
from fractions import Fraction

import pymupdf


_NUMBER = r"[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})"
_NUMBER_END = r"(?![\w%]|\.[0-9]|\s*[-+−*/^])"
_INTEGER = r"[1-9][0-9]{0,8}"
_SIZE = rf"(?:0|{_INTEGER})"
_WORDS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), range(1, 13)))
_COUNTS = rf"(?:{_INTEGER}|{'|'.join(_WORDS)})"
_PRE_ACTIVATION = re.compile(rf"\bpre[- ]activation\b[^?]{{0,170}}?(?:\bis\b|[:=]|\bbằng\b)\s*({_NUMBER}){_NUMBER_END}", re.I)
_QUESTION_SLOPE = re.compile(rf"\b(?:slope|hệ số góc)\s*(?:(?:is|of|là)\s+|(?:[αa]\s*)?=\s*)?({_NUMBER}){_NUMBER_END}", re.I)
_PRINTED_SLOPE = re.compile(rf"\bLeakyReLU\b[^()]{{0,85}}\(\s*with negative(?: input)? slope\s*(?:[αa]\s*=\s*)?({_NUMBER})\s*\)", re.I)
_BEFORE_EXP = re.compile(r"\b(?:passed to the exponential|before (?:the exponential|exponentiation)|trước khi lấy mũ)\b", re.I)
_ASSUMED_SLOPE = re.compile(r"\b(?:assume|assumed|giả sử)\b[^.;?]{0,45}\b(?:slope|hệ số góc)\b", re.I)
_PAPER_SLOPE = re.compile(r"\b(?:paper['’]s|the stated|the paper uses|bài báo dùng)\b", re.I)
_EXP_LEAKY = re.compile(r"\bexp\b.{0,60}LeakyReLU", re.I)
_HEADS = re.compile(rf"\b(?:K\s*=\s*)?({_COUNTS})\s+(?:independent\s+)?(?:heads?|đầu chú ý)\b", re.I)
_VALUES_PER_HEAD = re.compile(
    rf"\b(?:each\s*(?:head\s+)?(?:produces?|producing|outputs?|returning)|mỗi đầu (?:tạo|có))\s+"
    rf"(?:F\s*['′]\s*=\s*)?({_COUNTS})\s+(?:class scores?|features?|điểm lớp|đặc trưng)\b", re.I,
)
_AVERAGE = re.compile(r"\b(?:averag(?:e[ds]?|ing)|trung bình)\b", re.I)
_CONCATENATE = re.compile(r"\b(?:concatenat(?:e[ds]?|ing|ion)|nối)\b", re.I)
_FINAL_LAYER = re.compile(r"\b(?:prediction layer|final[- ]layer|lớp dự đoán|lớp cuối)\b", re.I)
_CONCAT_DIMENSION = re.compile(r"\b(?:consist of|has|contains|gives|yields)\s+K\s*(?:[×*·]\s*)?F\s*['′]\s+features\b", re.I)
_FINAL_AVERAGE = re.compile(r"\bfinal\s*(?:(?:\(prediction\)|prediction)\s*)?layer\b.{0,175}\baveraging\b.{0,130}\bsoftmax\b", re.I)
_SINGLE_HEAD = re.compile(r"\b(?:single[- ]head|one attention head|một đầu chú ý)\b", re.I)
_COMPLEXITY = re.compile(r"\b(?:complexity|độ phức tạp)\b", re.I)
_PRODUCT = r"\s*(?:[×·*]\s*)?"
_COMPLEXITY_FORMULA = re.compile(
    rf"\bO\s*\(\s*\|\s*V\s*\|{_PRODUCT}F{_PRODUCT}F\s*['′]\s*\+\s*\|\s*E\s*\|{_PRODUCT}F\s*['′]\s*\)", re.I,
)
_SIZE_FIELDS = tuple(re.compile(rf"{key}\s*=\s*({_SIZE}){_NUMBER_END}") for key in (
    r"\|\s*V\s*\|", r"\|\s*E\s*\|", r"\bF", r"\bF\s*['′]",
))


def calculate_leaky_attention_score(question, pdf_path):
    """Apply the paper's stated negative slope to a given pre-activation."""
    activation = _PRE_ACTIVATION.findall(question)
    slope = _QUESTION_SLOPE.findall(question)
    if (len(activation) != 1 or len(slope) != 1 or not _BEFORE_EXP.search(question)
            or not re.search(r"\bLeakyReLU\b", question, re.I) or question.count("?") > 1):
        return None
    value, coefficient = Fraction(activation[0]), Fraction(slope[0])
    assumed = _ASSUMED_SLOPE.search(question) and not _PAPER_SLOPE.search(question)
    locate = _pre_softmax_regions if assumed else lambda blocks: _slope_regions(blocks, coefficient)
    source = _find_attention_source(pdf_path, locate)
    if not source:
        return None
    if value < 0:
        calculation = f"{float(value):.8g} × {float(coefficient):.8g} = {float(value * coefficient):.8g}"
        answer = f"Đầu vào âm nên LeakyReLU cho điểm {calculation} trước khi lấy mũ"
    else:
        answer = f"Đầu vào không âm nên LeakyReLU giữ nguyên điểm {float(value):.8g} trước khi lấy mũ"
    if assumed:
        answer = "Với hệ số giả định trong câu hỏi, " + answer[0].lower() + answer[1:]
    return f"{answer} [Trang {source['page']}].", source


def calculate_head_dimensions(question, pdf_path):
    """Count output coordinates under attention-head averaging or concatenation."""
    heads = _HEADS.findall(question)
    values = _VALUES_PER_HEAD.findall(question)
    average = bool(_AVERAGE.search(question))
    concatenate = bool(_CONCATENATE.search(question))
    if (len(heads) != 1 or len(values) != 1 or not (average or concatenate)
            or average and not _FINAL_LAYER.search(question)
            or not re.search(r"\b(?:how many|bao nhiêu)\b", question, re.I)):
        return None
    count, width = [_WORDS.get(x.casefold()) or int(x) for x in (heads[0], values[0])]
    source = _find_attention_source(pdf_path, lambda blocks: _head_regions(blocks, average, concatenate))
    if not source:
        return None
    if average:
        answer = f"Lấy trung bình theo các head giữ {width} giá trị đầu ra mỗi nút trước softmax"
    else:
        answer = f"Nối các head cho {count} × {width} = {count * width} giá trị mỗi nút"
    if average and concatenate:
        answer += f" và nối các head cho {count} × {width} = {count * width} giá trị mỗi nút"
    return f"{answer} [Trang {source['page']}].", source


def calculate_attention_complexity(question, pdf_path):
    """Evaluate the stated single-head complexity expression at explicit sizes."""
    if (not _SINGLE_HEAD.search(question) or not _COMPLEXITY.search(question)
            or not re.search(r"\b(?:evaluate|what value|calculate|compute|tính)\b", question, re.I)):
        return None
    assignments = [field.findall(question) for field in _SIZE_FIELDS]
    if any(len(values) != 1 for values in assignments):
        return None
    nodes, edges, features, output = [int(values[0]) for values in assignments]
    if not features or not output:
        return None
    source = _find_attention_source(pdf_path, _complexity_regions)
    if not source:
        return None
    result = nodes * features * output + edges * output
    return (f"Thế kích thước đã cho vào biểu thức được {nodes} × {features} × {output} + {edges} × {output} = {result}, "
            f"nên cận là $O({result})$ với các kích thước đó [Trang {source['page']}]."), source


def _find_attention_source(pdf_path, locate):
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    sources = []
    with pymupdf.open(pdf_path) as document:
        for page in document:
            blocks = [
                (pymupdf.Rect(row[:4]), " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "",
                                                      unicodedata.normalize("NFKC", row[4])).split()))
                for row in page.get_text("blocks", flags=flags)
            ]
            for box in locate(blocks):
                bbox = pymupdf.Rect(box.x0 - 2, box.y0 - 2, box.x1 + 2, box.y1 + 2) & page.rect
                sources.append({"page": page.number + 1, "bbox": list(bbox)})
                if len(sources) > 1:
                    return None
    return sources[0] if sources else None


def _slope_regions(blocks, coefficient):
    for box, text in blocks:
        match = _PRINTED_SLOPE.search(text)
        if not match or Fraction(match[1]) != coefficient:
            continue
        nearby = [(rect, content) for rect, content in blocks if box.x0 - 4 <= rect.x0 < rect.x1 <= box.x1 + 5
                  and box.y1 - 4 <= rect.y0 <= box.y1 + 45]
        if _EXP_LEAKY.search(" ".join([text, *(content for _, content in nearby)])):
            region = pymupdf.Rect(box)
            for rect, _ in nearby:
                region |= rect
            yield region


def _pre_softmax_regions(blocks):
    for box, text in blocks:
        if not re.search(r"\battention coefficient\b", text, re.I):
            continue
        formulas = [rect for rect, content in blocks if box.x0 - 4 <= rect.x0
                    and (rect.x1 <= box.x1 + 5 or abs(box.x0 - rect.x0) <= 5)
                    and box.y1 <= rect.y0 <= box.y1 + 70 and _EXP_LEAKY.search(content)]
        if formulas:
            region = pymupdf.Rect(box)
            for rect in formulas:
                region |= rect
            yield region


def _head_regions(blocks, average, concatenate):
    concatenations = []
    for rect, text in blocks:
        if not _CONCAT_DIMENSION.search(text):
            continue
        context = [before for before, preceding in blocks if rect.x0 - 5 <= before.x0 < before.x1 <= rect.x1 + 8
                   and -12 <= rect.y0 - before.y1 <= 20 and _CONCATENATE.search(preceding)]
        if _CONCATENATE.search(text):
            concatenations.append(rect)
        elif context:
            concatenations.append(rect | max(context, key=lambda before: before.y1))
    averages = [rect for rect, text in blocks if _FINAL_AVERAGE.search(text)]
    if not average and len(concatenations) == 1:
        yield concatenations[0]
    elif average and len(averages) == 1:
        box = averages[0]
        if not concatenate:
            yield box
        elif len(concatenations) == 1:
            earlier = concatenations[0]
            if earlier == box or abs(earlier.x0 - box.x0) <= 10 and 0 <= box.y0 - earlier.y1 <= 45:
                yield earlier | box


def _complexity_regions(blocks):
    for box, text in blocks:
        if re.search(r"\b(?:time|computational) complexity\b", text, re.I) and _COMPLEXITY_FORMULA.search(text) and re.search(
            r"\bsingle (?:\w+\s+){0,3}(?:attention )?head\b", text, re.I
        ):
            yield box
