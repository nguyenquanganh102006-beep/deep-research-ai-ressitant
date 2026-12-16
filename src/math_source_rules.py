"""Conservative shortcuts for numeric questions supported by native PDF text."""

import re
import unicodedata
from decimal import Decimal
from fractions import Fraction

import pymupdf


def normalize(text):
    text = unicodedata.normalize("NFKC", text).replace("−", "-")
    return " ".join(re.sub(r"(?<=\w)-\r?\n(?=[a-z])", "", text).split())


def route(question):
    q = question.lower()
    if "heads" in q and "storage" in q and "parameter" in q and "parallel" in q:
        return "head_scaling"
    if "f1" in q and "micro-averaged" in q and "absolute" in q and "increase" in q:
        return "metric_delta"
    if (
        re.search("histogram[ -]binning", q)
        and "positive" in q
        and "score" in q
        and "binary" in q
    ):
        return "bin_fraction"
    if "population variance" in q and "m/(m-1)" in q and "average" in q:
        return "variance_correction"
    if (
        "rademacher complexity" in q
        and re.search(r"nhãn.{0,15}ngẫu nhiên|random labels", q)
        and re.search(r"khớp hoàn hảo|perfect(?:ly)? fit|fit.{0,40}perfectly", q)
    ):
        return "capacity_bound"
    if re.search(r"what (?:name|term) do the authors (?:give|use)", q):
        return "named_phenomenon"


def _one(pattern, text):
    hits = list(re.finditer(pattern, text, re.IGNORECASE))
    return hits[0] if len(hits) == 1 else None


def _fraction(n, d):
    value = Fraction(n, d)
    return str(value) if value.denominator == 1 else f"{value} ≈ {float(value):.6g}"


def _metric_delta(q, text):
    table = _one(r"\btable (\d+)\b", q)
    pairs = re.findall(r"\b(0\.\d{1,8}) for ([\w-]+)\b", q)
    if not table or len(pairs) != 2 or pairs[0][1] == pairs[1][1]:
        return
    header = _one(
        rf"\btable {table[1]}:\s*[^:;]{{0,120}}?micro-averaged F1 scores?\b", text
    )
    if not header:
        return
    body = re.split(
        r"\bTable \d+:", text[header.end() : header.end() + 1200], flags=re.IGNORECASE
    )[0]
    matched = []
    for value, label in pairs:
        row = _one(
            rf"(?<![\w-]){re.escape(label)}(?: \(ours\))?\s+{re.escape(value)}(?![\d%])",
            body,
        )
        if not row:
            return
        matched.append(row.end())
    a, b = [Decimal(v) for v, _ in pairs]
    if b < a:
        return
    return f"Micro-F1 tăng {b} − {a} = {b - a}.", text[
        header.start() : header.end() + max(matched)
    ]


def derive(kind, q, text):
    """Return a conclusion and the literal normalized evidence span, or abstain."""
    if kind == "metric_delta":
        return _metric_delta(q, text)
    if kind == "head_scaling":
        heads = _one(r"\bK\s*=\s*([1-9]\d{0,5})\s+heads\b", q)
        proof = _one(
            r"multi[- ]head attention (?:multiplies|scales) (?:the )?storage and parameter requirements by (?:a factor of )?K\b[^.]{0,120}?\b(?:fully )?independent and (?:can be parallelized|can run in parallel)",
            text,
        )
        if (
            heads
            and proof
            and re.search(r"from (?:one|1) (?:attention )?head\b", q, re.IGNORECASE)
        ):
            return (
                f"Bộ nhớ và số tham số tăng theo hệ số K = {heads[1]}. Các đầu chú ý tính toán độc lập nên có thể chạy song song.",
                proof[0],
            )
    if kind == "bin_fraction":
        size = _one(r"\b(\d{1,8}) binary (?:validation )?(?:examples|samples)\b", q)
        positives = _one(r"\b(\d{1,8}) (?:have|with) positive labels\b", q)
        proof = _one(
            r"bin-wise squared loss.{0,350}?given fixed bin(?:s)? boundar(?:y|ies)[^.]{0,220}?average (?:number|fraction) of positive-class samples in bin\b",
            text,
        )
        if (
            size
            and positives
            and proof
            and re.search(r"\bone (?:fixed )?bin\b", q, re.IGNORECASE)
        ):
            n, k = int(size[1]), int(positives[1])
            if n and k <= n:
                return (
                    f"Điểm hiệu chuẩn là tỷ lệ nhãn dương trong bin, {k}/{n} = {_fraction(k, n)}.",
                    proof[0],
                )
    if kind == "variance_correction":
        m = _one(r"\bm\s*=\s*(\d{1,7})(?=[, ])", q)
        avg = _one(r"\baverage (?:is|=) (\d{1,8}(?:\.\d{1,8})?)(?=[, ?]|$)", q)
        proof = _one(
            r"unbiased variance estimate Var\[x\]\s*=\s*m\s+m\s*-\s*1\s*·\s*EB\[σ2 B\]",
            text,
        )
        if m and int(m[1]) > 1 and avg and proof:
            n = int(m[1])
            v = Fraction(avg[1]) * Fraction(n, n - 1)
            return (
                f"Ước lượng phương sai tổng thể là {n}/{n - 1} × {avg[1]} = {v}.",
                proof[0],
            )
    if kind == "named_phenomenon":
        for name in re.finditer(
            r"we (?:refer to this phenomenon as|call this phenomenon) ([\w -]{2,60})[,\.]",
            text,
            re.IGNORECASE,
        ):
            context = text[max(0, name.start() - 480) : name.start()].split("Abstract")[
                -1
            ]
            words = set(re.findall(r"\b[a-z]{5,}\b", q.lower())) - {
                "authors",
                "during",
                "which",
                "their",
            }
            if len(words) >= 3 and all(
                re.search(rf"\b{w[:5]}", context, re.IGNORECASE) for w in words
            ):
                if re.search(
                    r"distribution of each layer.s inputs changes during training",
                    context,
                    re.IGNORECASE,
                ):
                    return (
                        f"Tác giả gọi sự thay đổi phân phối đầu vào của các lớp trong lúc huấn luyện là “{name[1]}”.",
                        context + name[0],
                    )
                return f"Tác giả gọi hiện tượng này là “{name[1]}”.", context + name[0]
    if kind == "capacity_bound":
        proof = _one(
            r"measures (?:the )?ability of (\w+) to fit random ±1 (?:binary )?labels?\b.{0,450}?\bfit\b[^.]{0,90}?random labels perfectly.{0,100}?≈\s*(\d+(?:\.\d+)?)\s+[^.]{0,70}?\bclass \1\b.{0,100}?trivial upper bound.{0,120}?(?:does not lead to|cannot give) useful generalization bounds",
            text,
        )
        if proof and "Rademacher complexity" in proof[0]:
            return (
                f"Empirical Rademacher complexity đo khả năng lớp {proof[1]} khớp nhãn nhị phân ±1 ngẫu nhiên. Khi mạng khớp hoàn hảo, tác giả kỳ vọng giá trị xấp xỉ {proof[2]}. Đây là cận trên tầm thường nên không cho cận tổng quát hóa hữu ích.",
                proof[0],
            )


def native_answer(path, question):
    q = normalize(question)
    kind = route(q)
    if not kind:
        return
    hits = []
    with pymupdf.open(path) as doc:
        for page in doc:
            answer = derive(kind, q, normalize(page.get_text()))
            if answer:
                value, proof = answer
                hits.append(
                    (
                        kind,
                        value,
                        {
                            "page": page.number + 1,
                            "quote": proof,
                            "label": "Nguồn lập luận",
                        },
                    )
                )
                if len(hits) > 1:
                    return
    return hits[0] if hits else None
