"""Compute batch-normalization quantities from explicit operands and printed definitions."""

import math
import re
import unicodedata
from fractions import Fraction

import pymupdf


_NUMBER = r"[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})"
_INTEGER = r"[1-9][0-9]{0,8}"
_BATCH = re.compile(r"\b(?:mini[- ]?batch\s+)?B\s*=\s*(?:\{([^{}\[\]]{1,450})\}|\[([^{}\[\]]{1,450})\])", re.I)
_NUMBER_END = r"(?![\w%]|\.[0-9]|\s*[-+*/^])"
_POINT = re.compile(rf"\bx\s*=\s*({_NUMBER}){_NUMBER_END}", re.I)
_EPSILON = re.compile(rf"(?<!\w)(?:epsilon|eps|[εϵǫ])\s*=\s*({_NUMBER}){_NUMBER_END}", re.I)
_IGNORE_EPSILON = re.compile(r"\b(?:ignore|ignoring|without|bỏ qua)\s+(?:epsilon|eps|[εϵǫ])\b|\bepsilon is ignored\b", re.I)
_NORMALIZED_REQUEST = re.compile(r"\b(?:normalized value|normalize|giá trị chuẩn hóa|chuẩn hóa)\b", re.I)
_UNSUPPORTED = re.compile(
    r"\b(?:unbiased|sample variance|weighted|compare|derive|gradient|inference|across channels|affine|"
    r"gamma|beta|[γβ]|không chệch|so sánh|đạo hàm|suy luận|biến đổi affine)\b", re.I,
)
_CAPTION = re.compile(r"^Algorithm\s+\d+[.:]\s+Batch Normali[sz](?:ing|ation)\s+Transform\b", re.I)
_INPUT = re.compile(r"^Input\s*:.{0,110}\bmini[- ]?batch\b", re.I)
_MEAN = re.compile(r"μ_?b(?:←|=)1/?m(?:m?[x∑σ])i=1x_?i")
_VARIANCE = re.compile(r"σ(?:\^?2_?b|_?b\^2)(?:←|=)1/?m(?:m?[x∑σ])i=1\(x_?i-μ_?b\)\^?2(?!\d)")
_RADICAND = r"σ(?:\^?2_?b|_?b\^2)\+[εϵǫ]"
_NORMALIZED = re.compile(rf"x_?i-μ_?b/?(?:(?P<native>p){_RADICAND}|(?:sqrt|√)\({_RADICAND}\))(?=//normaliz|y_?i(?:←|=)|$)")
_FLAT_DEFINITION = re.compile(
    r"\bbatch normalization\b.{0,180}\bmini[- ]?batch mean\s+(?:to|is|equals)\s+the arithmetic mean\b.{0,160}"
    r"\bmini[- ]?batch variance\s+(?:to|is|equals)\s+the average (?:of the )?squared deviations?\b.{0,180}"
    r"\(x\s*-\s*mean\)\s*/\s*sqrt\(variance\s*\+\s*epsilon\)", re.I,
)
_MAP_SIZE = re.compile(rf"\b(?:spatial size|kích thước(?: không gian)?)\s+({_INTEGER})\s*(?:by|×|x)\s*({_INTEGER}){_NUMBER_END}(?!\s*(?:by\b|x\b|[×*]))", re.I)
_BATCH_SIZE = re.compile(rf"\b(?:mini[- ]?batch size|batch size|lô nhỏ(?: có)?(?: kích thước)?)\s*(?:m\s*=\s*|[:=]\s*|of\s+)?({_INTEGER}){_NUMBER_END}(?!\s*×)", re.I)
_FEATURE_MAP = re.compile(r"\b(?:(?:a|one|that|each|per) (?:convolutional )?feature map|(?:một|mỗi) bản đồ đặc trưng|bản đồ đặc trưng đó)\b", re.I)
_PAIR_QUESTION = re.compile(r"\b(?:pairs?|cặp)\b", re.I)
_SHARED_STATS = re.compile(
    r"\b(?:all (?:the )?activations in a mini[- ]?batch,? over all (?:spatial )?locations|"
    r"across both the elements of a mini[- ]?batch and spatial locations)\b", re.I,
)
_PER_MAP = re.compile(
    r"\b(?:learn|uses?|has|receives|there is)\s+(?:a|one) pair\b.{0,65}(?:γ|gamma).{0,20}(?:β|beta)"
    r".{0,28}\bper feature map\b", re.I,
)


def calculate_batch_statistics(question, pdf_path):
    """Use a population denominator and the stated epsilon for a scalar training batch."""
    batches = _BATCH.findall(question)
    points = _POINT.findall(question)
    epsilons = _EPSILON.findall(question)
    if (len(batches) != 1 or len(points) != 1 or len(epsilons) > 1 or not _NORMALIZED_REQUEST.search(question)
            or _UNSUPPORTED.search(question) or not (epsilons or _IGNORE_EPSILON.search(question))):
        return None
    fields = [part.strip() for part in (batches[0][0] or batches[0][1]).split(",")]
    if not 1 <= len(fields) <= 50 or not all(re.fullmatch(_NUMBER, field) for field in fields):
        return None
    values = [Fraction(field) for field in fields]
    point = Fraction(points[0])
    epsilon = Fraction(epsilons[0]) if epsilons else Fraction(0)
    if epsilon < 0 or point not in values:
        return None
    source = _find_definition(pdf_path, _training_regions)
    if source is None:
        return None
    count = len(values)
    mean = sum(values) / count
    variance = sum((value - mean) ** 2 for value in values) / count
    denominator_squared = variance + epsilon
    answer = f"Trung bình $\\mu_B={mean}$ và phương sai theo mẫu số $m={count}$ là $\\sigma_B^2={variance}$."
    if denominator_squared == 0:
        answer += f" Mẫu số bằng 0 nên giá trị chuẩn hóa của $x={point}$ không xác định"
    else:
        difference = point - mean
        normalized = float(difference) / math.sqrt(float(denominator_squared))
        answer += (f" Giá trị chuẩn hóa của $x={point}$ là "
                   rf"$\frac{{{difference}}}{{\sqrt{{{denominator_squared}}}}}\approx {normalized:.8g}$")
    return f"{answer} [Trang {source['page']}].", source


def calculate_convolutional_batch_counts(question, pdf_path):
    """Count spatial samples for one feature map and its pair of learned parameters."""
    sizes = _MAP_SIZE.findall(question)
    batches = _BATCH_SIZE.findall(question)
    if (len(sizes) != 1 or len(batches) != 1 or not _FEATURE_MAP.search(question) or not _PAIR_QUESTION.search(question)
            or not re.search(r"\b(?:batch normalization|batchnorm|chuẩn hóa batch)\b", question, re.I)
            or not re.search(r"(?:γ|gamma)\s*(?:/|,|and|và)\s*(?:β|beta)", question, re.I)):
        return None
    source = _find_definition(pdf_path, _feature_map_regions)
    if source is None:
        return None
    m = int(batches[0])
    height, width = map(int, sizes[0])
    answer = (f"Thống kê Batch Normalization cho một bản đồ đặc trưng dùng ${m}\\times{height}\\times{width}"
              f"={m * height * width}$ giá trị kích hoạt. Bản đồ đó có một cặp tham số $\\gamma,\\beta$ học được")
    return f"{answer} [Trang {source['page']}].", source


def _find_definition(pdf_path, locate):
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    sources = []
    with pymupdf.open(pdf_path) as document:
        for page in document:
            blocks = [(pymupdf.Rect(row[:4]), row[4]) for row in page.get_text("blocks", flags=flags)]
            for region in locate(page, blocks):
                bbox = pymupdf.Rect(region.x0 - 2, region.y0 - 2, region.x1 + 2, region.y1 + 2) & page.rect
                sources.append({"page": page.number + 1, "bbox": list(bbox)})
                if len(sources) > 1:
                    return None
    return sources[0] if sources else None


def _feature_map_regions(_page, blocks):
    for box, text in blocks:
        prose = " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text).split())
        if _SHARED_STATS.search(prose) and _PER_MAP.search(prose):
            yield box


def _training_regions(page, blocks):
    for caption, text in blocks:
        if _FLAT_DEFINITION.search(" ".join(text.split())):
            yield caption
        if not _CAPTION.match(" ".join(text.split())):
            continue
        inputs = [box for box, value in blocks if _INPUT.match(" ".join(value.split()))
                  and abs(box.x0 - caption.x0) <= 10 and 0 < caption.y0 - box.y1 <= 225]
        if len(inputs) != 1:
            continue
        region = inputs[0] | caption
        algorithm = re.sub(r"\s+", "", unicodedata.normalize("NFKC", page.get_text(clip=region)).casefold())
        algorithm = algorithm.replace("−", "-")
        if (_MEAN.search(algorithm) and _VARIANCE.search(algorithm)
                and (normalized := _NORMALIZED.search(algorithm))
                and (not normalized["native"] or _radical_covers_epsilon(page, region))):
            yield region


def _radical_covers_epsilon(page, region):
    """Check the TeX radical bar before treating the split epsilon as inside the root."""
    spans = [span for block in page.get_text("dict", clip=region)["blocks"]
             for line in block.get("lines", []) for span in line["spans"]]
    bars = [pymupdf.Rect(bounds) for kind, bounds in page.get_bboxlog()
            if kind in {"fill-imgmask", "stroke-path", "fill-path"}]
    for radical in spans:
        if radical["text"].strip() != "p" or not radical["font"].startswith("CMEX"):
            continue
        root = pymupdf.Rect(radical["bbox"])
        for span in spans:
            if span["text"].strip() not in {"ε", "ϵ", "ǫ"}:
                continue
            value = pymupdf.Rect(span["bbox"])
            if not 0 <= value.x0 - root.x1 <= 55 or not root.y0 <= value.y0 < root.y1:
                continue
            if any(abs(bar.x0 - root.x1) <= 0.6 and 0 < bar.height <= 1.5
                   and abs(bar.y1 - radical["origin"][1]) <= 0.7 and bar.x1 >= value.x1 - 0.5 for bar in bars):
                return True
    return False
