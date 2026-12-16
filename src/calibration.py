"""Calculate expected calibration error from explicit bin data and a PDF definition."""

import math
import re
import unicodedata
from fractions import Fraction

import pymupdf

from src.softmax import _NUMBER as _LOGIT_NUMBER, _question_values, softmax_weights


_ECE = r"(?:ECE|expected calibration error|sai số hiệu chuẩn kỳ vọng)"
_REQUEST = re.compile(
    rf"\b(?:what\s+is|calculate|compute|tính)\s+(?:the\s+)?{_ECE}"
    r"(?:\s+(?:as a percentage|in percent|theo phần trăm))?\s*[?.]?\s*$",
    re.I,
)
_UNSUPPORTED = re.compile(
    r"\b(?:unweighted|macro|classwise|class-wise|adaptive bins|compare|explain|contrast|"
    r"exclude|merge|ignore|re-bin|không trọng số|so sánh|giải thích|"
    r"bỏ qua|loại bỏ|gộp nhóm)\b",
    re.I,
)
_NUMBER = r"\d{1,12}(?:\.\d{1,12})?%?"
_SEPARATOR = r"\s*(?:,\s*(?:(?:and|và)\s+)?|\s+(?:and|và)\s+)"
_VALUES = rf"{_NUMBER}(?:{_SEPARATOR}{_NUMBER})*"
_FIELDS = tuple(
    re.compile(
        rf"\b(?:{label})\s*(?:(?:are|là)\s+|[:=]\s*)?"
        rf"(?:\[\s*({_VALUES})\s*\]|({_VALUES}))"
        r"(?=\s*(?:[;?]|\.(?!\d)|,\s*[^\d\s]|\band\b|\bvà\b|$))",
        re.I,
    )
    for label in (
        r"(?:bin )?counts|số (?:mẫu|phần tử)",
        r"(?:bin )?accuracies|độ chính xác",
        r"(?:mean|average) confidences|độ tin cậy trung bình",
    )
)
_BIN_WEIGHT = re.compile(r"\bweighted (?:average|mean)\b.{0,150}\bbins?\b", re.I)
_PROSE_DEFINITION = re.compile(
    r"\babsolute (?:differences?|gaps?)\b.{0,100}\baccuracy\b.{0,40}\bconfidence\b", re.I
)
_COUNT_WEIGHTS = re.compile(
    r"\bweights?\b.{0,70}\b(?:sample counts?|proportions?|fractions?|number of samples)\b",
    re.I,
)
_EQUATION_DEFINITION = re.compile(
    r"\bECE\s*=.{0,70}\|\s*b\s*[_ ]?m\s*\|\s*(?:/\s*)?n\s*"
    r"\|+\s*acc\s*\(.{1,20}?\)\s*[-−]\s*conf\s*\(.{1,20}?\)\s*\|+",
    re.I,
)
_MCE = r"(?:MCE|maximum calibration error|sai số hiệu chuẩn lớn nhất)"
_MCE_REQUEST = re.compile(rf"\b(?:what\s+is|compute|calculate|tính)\s+(?:the\s+)?{_MCE}\b", re.I)
_GAPS = re.compile(
    rf"\b(?:absolute (?:calibration )?gaps|(?:calibration )?gaps|độ lệch hiệu chuẩn(?: tuyệt đối)?)"
    rf"\s*(?:(?:are|là)\s+|[:=]\s*)?(?:\[\s*({_VALUES})\s*\]|({_VALUES}))"
    r"(?=\s*(?:[;?]|\.(?!\d)|$))", re.I,
)
_MCE_ANCHOR = re.compile(r"\bMCE\s*(?:=|is\s+(?:the\s+)?(?:largest|maximum))", re.I)
_MCE_FORMULA = re.compile(
    r"\bMCE\s*=\s*max\b[^|]{0,80}\|\s*acc\s*\([^)]{1,24}\)\s*[-−]\s*conf\s*\([^)]{1,24}\)\s*\|",
    re.I,
)
_MCE_PROSE = re.compile(r"\bMCE\s+is\s+(?:the\s+)?(?:largest|maximum)\s+absolute\s+(?:calibration\s+)?gap\b", re.I)
_TEMPERATURE_REQUEST = re.compile(r"\b(?:temperature scaling|hiệu chỉnh nhiệt độ)\b", re.I)
_TEMPERATURE = re.compile(rf"\bT\s*=\s*({_LOGIT_NUMBER})(?![\w.%+*/^−-]|\s*[+*/^−-])", re.I)
_QUERY_RESULT = re.compile(r"\b(?:confidence|probabilit(?:y|ies)|argmax|predicted class|độ tin cậy|xác suất|lớp dự đoán)\b", re.I)
_OVA = re.compile(r"\bone[- ](?:versus|vs\.?)[- ](?:all|rest)\b", re.I)
_OVA_SCORES = re.compile(
    r"\b(?:unnormalized|un-normalized|chưa chuẩn hóa)\s+(?:class\s+)?(?:scores|probabilities)\b"
    r"\s*(?:(?:are|là)\s+|[:=]\s*)?\[([^\]]{1,400})\]", re.I,
)
_TEMPERATURE_MODIFIER = re.compile(r"\b(?:matrix|vector scaling|bias|mask|per[- ]class|compare|before and after|gradient|derivative)\b", re.I)
_OVA_MODIFIER = re.compile(r"\b(?:softmax|temperature|sigmoid|logits|compare|before and after|gradient|derivative)\b", re.I)
_POSITIVE_T = re.compile(r"\b(?:scalar(?: parameter)?\s+T\s*>\s*0(?![.,]\d)|positive (?:scalar|temperature)(?: parameter)?\s+T)\b", re.I)
_SCALED_SOFTMAX = re.compile(r"(?:σ\s*sm|softmax)\s*\(\s*[zℓ][\w\s]{0,12}/\s*T\s*\)", re.I)
_OVA_SUM = re.compile(r"\bnormalized by\s+(?:the sum\b|[P∑]\s*[Kk]?\s*k\s*=\s*1)", re.I)
_RELIABILITY = re.compile(r"\b(?:reliability diagrams?|biểu đồ độ tin cậy)\b", re.I)
_AXES = re.compile(r"\b(?:sample\s+)?accuracy (?:as a function of|against|versus) (?:the )?confidence\b", re.I)
_IDENTITY = re.compile(r"\b(?:identity (?:function|line|diagonal)|accuracy (?:equals|is equal to) confidence)\b", re.I)


def _bin_values(question):
    if not _REQUEST.search(question) or _UNSUPPORTED.search(question) or question.count("?") > 1:
        return None
    columns = []
    for field in _FIELDS:
        matches = list(field.finditer(question))
        if len(matches) != 1:
            return None
        values = re.findall(_NUMBER, matches[0][1] or matches[0][2])
        columns.append(values)
    counts, accuracies, confidences = columns
    if not (1 <= len(counts) == len(accuracies) == len(confidences) <= 50):
        return None
    if not all(count.isdecimal() and count.isascii() for count in counts):
        return None
    counts = [int(count) for count in counts]
    probabilities = [
        [_probability(value) for value in values]
        for values in (accuracies, confidences)
    ]
    if not sum(counts) or any(not 0 <= p <= 1 for values in probabilities for p in values):
        return None
    return counts, *probabilities


def _definition_page(pdf_path):
    pages = []
    with pymupdf.open(pdf_path) as document:
        for page in document:
            raw = unicodedata.normalize("NFKC", page.get_text()).replace("\x0c", "|")
            text = " ".join(raw.split())
            definitions = (
                text[max(0, match.start() - 120):match.end() + 220]
                for match in _BIN_WEIGHT.finditer(text)
            )
            if any(
                _EQUATION_DEFINITION.search(region)
                or (re.search(r"\bECE\b", region, re.I) and _PROSE_DEFINITION.search(region)
                    and _COUNT_WEIGHTS.search(region))
                for region in definitions
            ):
                pages.append(page.number + 1)
    return pages[0] if len(pages) == 1 else None


def calculate_ece(question, pdf_path):
    """Return the standard ECE and its source page for a complete bin calculation."""
    values = _bin_values(question)
    if values is None:
        return None
    page = _definition_page(pdf_path)
    if page is None:
        return None
    counts, accuracies, confidences = values
    gaps = [abs(accuracy - confidence) for accuracy, confidence in zip(accuracies, confidences)]
    total = sum(counts)
    result = sum(count * gap for count, gap in zip(counts, gaps)) / total
    answer = f"ECE = {float(result):.8g} ({float(result * 100):.8g}%)."
    if len(counts) <= 6:
        terms = " + ".join(f"{count} × {float(gap):.8g}" for count, gap in zip(counts, gaps))
        answer = f"ECE = ({terms}) / {total} = {float(result):.8g} ({float(result * 100):.8g}%)."
    return f"{answer} [Trang {page}]", page


def _probability(value):
    number = Fraction(value.rstrip("%"))
    return number / 100 if value.endswith("%") else number


def calculate_reliability_position(question, pdf_path):
    """Compare the two given probabilities using the orientation printed in the PDF."""
    if not _RELIABILITY.search(question) or not re.search(
        r"\b(?:overconfident|underconfident|identity line|quá tự tin|thiếu tự tin|đường chéo)\b", question, re.I,
    ):
        return None
    fields = [
        re.findall(rf"\b(?:{label})\s*(?:(?:is|là)\s+|=\s*)?({_NUMBER})(?![\w%]|\.\d|,\d)", question, re.I)
        for label in (
            "confidence|độ tin cậy(?: trung bình)?",
            "accuracy|độ chính xác(?: thực nghiệm)?",
        )
    ]
    if any(len(values) != 1 for values in fields):
        return None
    confidence, accuracy = (_probability(values[0]) for values in fields)
    if not all(0 <= value <= 1 for value in (confidence, accuracy)):
        return None
    source = _calibration_region(pdf_path, _RELIABILITY, lambda text: _AXES.search(text) and _IDENTITY.search(text))
    if not source:
        return None
    if accuracy == confidence:
        verdict = "Nhóm được hiệu chuẩn đúng và nằm trên đường chéo y = x vì độ chính xác bằng độ tin cậy"
    else:
        above = accuracy > confidence
        calibration = "thiếu tự tin (underconfident)" if above else "quá tự tin (overconfident)"
        position = "phía trên" if above else "phía dưới"
        relation = "cao hơn" if above else "thấp hơn"
        gap = float(abs(accuracy - confidence))
        verdict = (
            f"Nhóm {calibration} và nằm {position} đường chéo y = x vì độ chính xác "
            f"{float(accuracy):.8g} {relation} độ tin cậy {float(confidence):.8g} một khoảng {gap:.8g}"
        )
    return f"{verdict} [Trang {source['page']}].", source


def _calibration_region(pdf_path, anchor, supports_definition, *, right_extension=12):
    """Keep the printed definition and any adjacent formula in the same PDF column."""
    sources = []
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for page in document:
            blocks = [(pymupdf.Rect(row[:4]), " ".join(unicodedata.normalize("NFKC", row[4]).split()))
                      for row in page.get_text("blocks", flags=flags)]
            for i, (box, text) in enumerate(blocks):
                if not anchor.search(text):
                    continue
                region = pymupdf.Rect(box)
                available = [(part_box, part) for part_box, part in blocks[i + 1:]
                             if box.x0 - 6 <= part_box.x0 < part_box.x1 <= box.x1 + right_extension
                             and box.y0 <= part_box.y0 <= box.y0 + 170]
                for part_box, part in [(box, ""), *available]:
                    if part_box.y0 - region.y1 > 20:
                        break
                    region |= part_box
                    text += " " + part
                    if supports_definition(text):
                        bbox = pymupdf.Rect(region.x0 - 2, region.y0 - 2, region.x1 + 2, region.y1 + 2) & page.rect
                        sources.append({"page": page.number + 1, "bbox": list(bbox)})
                        break
    unique = {source["page"]: source for source in reversed(sources)}
    return next(iter(unique.values())) if len(unique) == 1 else None


def calculate_mce(question, pdf_path):
    """Select the maximum of the explicitly given calibration gaps and report ties."""
    matches = list(_GAPS.finditer(question))
    if (len(matches) != 1 or not _MCE_REQUEST.search(question) or _UNSUPPORTED.search(question)
            or question.count("?") > 2):
        return None
    gaps = [_probability(value) for value in re.findall(_NUMBER, matches[0][1] or matches[0][2])]
    if not 1 <= len(gaps) <= 50 or not all(0 <= gap <= 1 for gap in gaps):
        return None
    source = _calibration_region(pdf_path, _MCE_ANCHOR,
                                 lambda text: _MCE_FORMULA.search(text) or _MCE_PROSE.search(text),
                                 right_extension=110)
    if not source:
        return None
    maximum = max(gaps)
    indices = [str(i) for i, gap in enumerate(gaps, 1) if gap == maximum]
    bins = f"nhóm thứ {indices[0]}" if len(indices) == 1 else f"các nhóm đồng hạng ở vị trí {', '.join(indices)}"
    return f"MCE là độ lệch lớn nhất, bằng {float(maximum):.8g} ({float(maximum * 100):.8g}%) tại {bins} [Trang {source['page']}].", source


def calculate_temperature_confidence(question, pdf_path):
    """Scale logits with a positive temperature and preserve the set of top classes."""
    if not _TEMPERATURE_REQUEST.search(question) or not _QUERY_RESULT.search(question) or _TEMPERATURE_MODIFIER.search(question):
        return None
    values = _question_values(question)
    scales = _TEMPERATURE.findall(question)
    if not values or len(scales) != 1 or not all(re.fullmatch(_LOGIT_NUMBER, value, re.I) for value in values):
        return None
    temperature = Fraction(scales[0])
    if temperature <= 0:
        return None
    source = _calibration_region(pdf_path, _TEMPERATURE_REQUEST,
                                 lambda text: _POSITIVE_T.search(text) and _SCALED_SOFTMAX.search(text))
    if not source:
        return None
    logits = [Fraction(value) for value in values]
    weights = softmax_weights(logits, temperature)
    total = math.fsum(weights)
    top_classes = _top_classes(logits)
    confidence = 1 / total
    answer = f"Chia các logit cho $T={scales[0]}$ trước softmax."
    scaled = [logit / temperature for logit in logits]
    if len(scaled) <= 6 and all(abs(logit) <= 10**100 for logit in scaled):
        vector = ", ".join(f"{float(value):.8g}" for value in scaled)
        answer = f"Chia các logit cho $T={scales[0]}$ được [{vector}] trước softmax."
    answer += f" Độ tin cậy cao nhất xấp xỉ {confidence:.8g}."
    if re.search(r"\b(?:probabilities|các xác suất)\b", question, re.I):
        answer += f" Các xác suất lần lượt là [{', '.join(f'{w / total:.8g}' for w in weights)}]."
    answer += f" Argmax giữ nguyên {top_classes} vì $T > 0$ [Trang {source['page']}]."
    return answer, source


def calculate_ova_probabilities(question, pdf_path):
    """Normalize explicitly given one-versus-all probabilities by their sum."""
    if not _OVA.search(question) or not _QUERY_RESULT.search(question) or _OVA_MODIFIER.search(question):
        return None
    matches = _OVA_SCORES.findall(question)
    if len(matches) != 1:
        return None
    raw = [field.strip() for field in matches[0].split(",")]
    if not 2 <= len(raw) <= 32 or not all(re.fullmatch(_NUMBER, value) for value in raw):
        return None
    values = [_probability(value) for value in raw]
    total = sum(values)
    if not total or not all(0 <= value <= 1 for value in values):
        return None
    source = _calibration_region(
        pdf_path, _OVA, lambda text: (
            re.search(r"\bunnormalized (?:probability vector|class scores)\b", text, re.I)
            and re.search(r"\bargmax\b", text, re.I) and _OVA_SUM.search(text)
        ),
    )
    if not source:
        return None
    probabilities = [value / total for value in values]
    vector = ", ".join(f"{float(value):.8g}" for value in probabilities)
    answer = (f"Tổng điểm là {float(total):.8g}, nên chia từng điểm cho tổng được [{vector}]. "
              f"Argmax là {_top_classes(values)} với độ tin cậy {float(max(probabilities)):.8g} [Trang {source['page']}].")
    return answer, source


def _top_classes(values):
    maximum = max(values)
    indices = [str(i) for i, value in enumerate(values, 1) if value == maximum]
    return f"lớp thứ {indices[0]}" if len(indices) == 1 else f"các lớp đồng hạng ở vị trí {', '.join(indices)}"
