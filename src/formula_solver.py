"""Opt-in solver for displayed equations with verified OCR and explicit inputs."""

import json
import re
import subprocess
import tempfile
from pathlib import Path

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]


def family(question):
    q = question.lower()
    if "variance" in q and "mean" in q and "normaliz" in q and "epsilon" in q:
        return "normalization"
    if "softmax" in q and "logits" in q and "coefficients" in q:
        return "softmax"
    if (
        re.search(r"hệ tuyến tính|linear system", q)
        and "xw=y" in q.replace(" ", "")
        and "α" in q
    ):
        return "system"


def locate(doc, kind):
    """Use native word anchors, excluding equation numbers and adjacent columns."""
    for page in doc:
        words = page.get_text("words")
        for i, w in enumerate(words):
            if kind == "normalization" and w[4].startswith("←x"):
                group = [
                    v
                    for v in words
                    if w[0] - 20 <= v[0] <= w[0] + 55 and w[1] - 2 <= v[1] <= w[1] + 20
                ]
                if not any("σ" in v[4] for v in group):
                    continue
                # Tall math glyph bounds extend below the actual radical.
                rect = pdf.Rect(
                    min(v[0] for v in group) - 4,
                    w[1] + 1,
                    max(v[2] for v in group) + 8,
                    w[1] + 30,
                )
            elif kind == "softmax" and w[4].startswith("softmax") and i >= 2:
                group = words[i - 2 : i + 6]
                if sum("exp(" in v[4] for v in group) != 2:
                    continue
                rect = pdf.Rect(group[0][:4])
                for v in group[1:]:
                    rect |= pdf.Rect(v[:4])
                rect += (-5, -4, 10, 6)
            elif kind == "system" and [v[4] for v in words[i : i + 4]] == [
                "XXT",
                "α",
                "=",
                "y",
            ]:
                rect = (pdf.Rect(w[:4]) | pdf.Rect(words[i + 3][:4])) + (-4, -5, 9, 4)
            else:
                continue
            yield page.number + 1, rect & page.rect


def read_formula(path, kind, model_dir):
    with pdf.open(path) as doc:
        hits = list(locate(doc, kind))
        if len(hits) != 1:
            return
        n, rect = hits[0]
        image = doc[n - 1].get_pixmap(matrix=pdf.Matrix(4, 4), clip=rect).tobytes("png")
    with tempfile.TemporaryDirectory() as tmp:
        crop = Path(tmp) / "formula.png"
        crop.write_bytes(image)
        raw = subprocess.check_output(
            [
                "py",
                "-3.10",
                "-X",
                "utf8",
                str(ROOT / "scripts/unimer_worker.py"),
                str(model_dir),
                str(crop),
            ],
            timeout=90,
        )
    return {"page": n, "bbox": list(rect), "latex": json.loads(raw)}


# Never evaluate OCR or question text as code. Match a known mathematical
# structure, then construct the corresponding expression from numeric atoms.
FORMS = {
    "normalization": r"\widehat{x}_{i}\leftarrow\frac{x_{i}-\mu_{\mathcal{B}}}{\sqrt{\sigma_{\mathcal{B}}^{2}+\epsilon}}",
    "softmax": r"\alpha_{ij}=\mathrm{softmax}_{j}(e_{ij})=\frac{\exp(e_{ij})}{\sum_{k\in\mathcal{N}_{i}}\exp(e_{ik})}",
    "system": r"XX^{T}\alpha=y",
}
NUMBER = r"-?\d{1,9}(?:\.\d{1,8})?"


def calculate(kind, question, latex):
    from sympy import Rational, exp, simplify, sqrt

    if kind not in FORMS or "".join(latex.split()).removesuffix(".") != FORMS[kind]:
        return
    q = question.lower()
    if kind == "system":
        return "Hệ tuyến tính", "$" + FORMS[kind] + "$"
    if kind == "normalization":

        def scalar(name):
            matches = re.findall(
                rf"\b{name}\s*(?:=|is)\s*({NUMBER})(?=[,? )]|$|\.(?!\d))", q
            )
            if len(matches) == 1:
                return Rational(matches[0])

        x, eps = scalar("x"), scalar("epsilon")
        if x is None or eps is None or eps < 0:
            return
        batch = re.findall(r"\bb\s*=\s*\{([^{}]+)\}", q)
        if batch:
            if len(batch) != 1 or "population" not in q:
                return
            values = [t.strip() for t in batch[0].split(",")]
            if not 2 <= len(values) <= 64 or not all(
                re.fullmatch(NUMBER, t) for t in values
            ):
                return
            xs = list(map(Rational, values))
            if x not in xs:
                return
            mean = sum(xs) / len(xs)
            variance = sum((v - mean) ** 2 for v in xs) / len(xs)
        else:
            mean, variance = scalar("mean"), scalar("variance")
        if mean is None or variance is None or variance < 0 or variance + eps <= 0:
            return
        denominator = sqrt(variance + eps)
        z = (x - mean) / denominator
        if simplify(z * denominator + mean - x) != 0:
            return
        return (
            "Chuẩn hóa",
            f"μ = {mean}, σ² = {variance}, x̂ = ({x} − ({mean}))/√({variance} + {eps}) = {z}",
        )

    count = re.search(
        r"\b(\d+|two|three|four|five|six|seven|eight|nine|ten) neighbou?rs\b", q
    )
    logits = re.findall(r"\be_i(\d+)\s*=\s*([^,?\s]+)", q)
    if not 2 <= len(logits) <= 12 or len(re.findall(r"\be_i\d+", q)) != len(logits):
        return
    if count:
        words = [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
        ]
        if count[1] not in (
            str(len(logits)),
            words[len(logits)] if len(logits) < len(words) else "",
        ):
            return
    weights = []
    for j, (idx, term) in enumerate(logits, 1):
        if idx != str(j):
            return
        term = term.removesuffix(".")
        if re.fullmatch(rf"ln\({NUMBER}\)", term):
            weight = Rational(term[3:-1])
            if weight <= 0:
                return
        elif re.fullmatch(NUMBER, term) and abs(Rational(term)) <= 100:
            weight = exp(Rational(term))
        else:
            return
        weights.append(weight)
    total = sum(weights)
    result = [v / total for v in weights]
    if simplify(sum(result) - 1) != 0:
        return
    return "Softmax", f"exp(e) = {tuple(weights)}, tổng = {total}, α = {tuple(result)}"


def solve(question, path, model_dir, client, model, seed):
    kind = family(question)
    if not kind or not (Path(model_dir) / "manifest.json").is_file():
        return
    try:
        source = read_formula(path, kind, model_dir)
    except (OSError, subprocess.SubprocessError, ValueError, pdf.FileDataError):
        return
    if not source:
        return
    result = calculate(kind, question, source["latex"])
    if not result:
        return
    label, value = result
    if kind == "system":
        with pdf.open(path) as doc:
            context = " ".join(doc[source["page"] - 1].get_text().split())
        proof = re.search(
            r"w = XT α lies in the span.{0,160}?Xw = y.{0,160}?XXT α = y"
            r".{0,550}?Gram matrix.{0,100}?K = XXT",
            context,
        )
        if proof:
            source["quote"] = proof[0]
            label = "Phép thế"
            value = f"từ không gian sinh của dữ liệu có w = Xᵀα. Thay vào Xw = y thu được {value}, với XXᵀ là ma trận Gram (kernel)."
    # Let the model phrase the conclusion, keeping math and citation immutable.
    suffix = f"{value} [Trang {source['page']}]"
    prefixes = [
        label + " cho kết quả ",
        label + " được xác định như sau, ",
        label + " là ",
    ]
    reply = client.chat(
        model=model,
        think=False,
        stream=False,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Câu hỏi: {question}\nNguồn: {source['latex']}\n"
                    f"Chọn một mở đầu trong {prefixes} rồi chép nguyên văn phần sau, không thêm gì: {suffix}"
                ),
            }
        ],
        options={
            "temperature": 0.15,
            "num_ctx": 4096,
            "num_predict": 220,
            **({"seed": seed} if seed is not None else {}),
        },
    )
    text = (reply.message.content or "").strip()
    accepted = text in {prefix + suffix for prefix in prefixes}
    answer = text if accepted else f"{label} — {suffix}"
    return answer, source, accepted, reply
