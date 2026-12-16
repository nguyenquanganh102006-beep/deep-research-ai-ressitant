"""Select training statements and bounded pseudocode for grounded RL answers."""

import re
import unicodedata

import pymupdf


_LOSS = re.compile(r"\b(?:loss|objective|hàm mất mát|hàm mục tiêu)\b", re.I)
_SHARED = re.compile(r"\b(?:shar(?:e|es|ed|ing)|dùng chung|chia sẻ)\b", re.I)
_CRITIC = re.compile(r"\b(?:value[- ]function|hàm giá trị|critic)\b", re.I)
_POLICY = re.compile(r"\b(?:policy|chính sách|actor)\b", re.I)
_ADVANTAGE = re.compile(r"\b(?:advantages?|lợi thế)\b", re.I)
_NORMALIZE = re.compile(r"\b(?:normali[sz]\w*|standardi[sz]\w*|whiten\w*|chuẩn hóa)\b", re.I)
_CUTOFF = re.compile(r"\b(?:time[- ]limits?|truncat\w*|giới hạn thời gian|cắt ngắn)\b", re.I)
_BOOTSTRAP = re.compile(r"\b(?:bootstrap\w*|terminal|kết thúc thực sự)\b", re.I)
_ALGORITHM = re.compile(r"^Algorithm\s+(\d+(?:\.\d+)*)\s*[:.]?\s+(.+)", re.I)
_ADVANTAGE_STEP = re.compile(r"\b(?:compute|estimate|calculate)\s+(?:the\s+)?advantage", re.I)
_SURROGATE_STEP = re.compile(r"\b(?:optimi[sz]e|maximi[sz]e|minimi[sz]e)\s+(?:the\s+)?surrogate\b", re.I)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[“\"]?[A-Z])")
_LOSS_CONDITION = re.compile(r"\b(?:if|when|for)\b", re.I)
_ENTROPY = re.compile(r"\bentropy (?:bonus|term|regulari[sz]ation)\b", re.I)
_RATIO = re.compile(r"\b(?:probability ratio|ratio|tỷ lệ|tỉ lệ)\b", re.I)
_REFERENCE_PARAMETER = re.compile(r"(?:θ|theta)[ _{]*(?:old|ref)\b", re.I)
_REFERENCE_VALUE = re.compile(r"\br(?:_?t)?\s*\(\s*(?:θ|theta)\s*(?:old|ref)\s*\)\s*=\s*1\b(?!\.\d)", re.I)
_RATIO_START = re.compile(r"\b(?:start(?:ing)? point|initial point)\b.{0,85}?\br\s*=\s*1\b(?!\.\d)", re.I)


def find_training_evidence(pdf_path, question, evidence):
    """Keep the exact loss description or the method and relevant settings."""
    if question.count("?") > 1:
        return None
    if all(pattern.search(question) for pattern in (_LOSS, _SHARED, _CRITIC, _POLICY)):
        mode = "shared_loss"
    elif _ADVANTAGE.search(question) and _NORMALIZE.search(question):
        mode = "normalization"
    elif _CUTOFF.search(question) and _BOOTSTRAP.search(question):
        mode = "trajectory_end"
    elif _RATIO.search(question) and _REFERENCE_PARAMETER.search(question) and re.search(
        r"\b(?:biểu thị|ý nghĩa|mean|represent|indicate)\b", question, re.I,
    ):
        mode = "reference_ratio"
    else:
        return None

    names = set(re.findall(r"\b[A-Z][A-Z0-9]{2,}\b", question))
    if mode in {"normalization", "trajectory_end"} and not names:
        return None
    retrieved = {item["page_start"] for item in evidence}
    candidates = []
    settings = []
    with pymupdf.open(pdf_path) as document:
        for page in document:
            n = page.number + 1
            if mode in {"shared_loss", "reference_ratio"} and n not in retrieved:
                continue
            blocks = [
                (pymupdf.Rect(block[:4]), block[4])
                for block in page.get_text("blocks", flags=pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES)
            ]
            if mode == "shared_loss":
                for box, raw in blocks:
                    sentences = _SENTENCE_BREAK.split(_clean(raw))
                    for i, sentence in enumerate(sentences):
                        if not all(pattern.search(sentence) for pattern in (_LOSS_CONDITION, _LOSS, _SHARED, _CRITIC, _POLICY)):
                            continue
                        following = sentences[i + 1] if i + 1 < len(sentences) else ""
                        content = f"{sentence} {following}" if _ENTROPY.search(following) else sentence
                        candidates.append(_chunk(n, box, content, mode, "Mô tả hàm mất mát"))
                continue
            for index, (box, raw) in enumerate(blocks):
                text = _clean(raw)
                if mode == "reference_ratio":
                    if _RATIO.search(text) and _REFERENCE_VALUE.search(text):
                        candidates.append(_chunk(n, box, text, mode, "Định nghĩa tỷ lệ xác suất"))
                    elif _RATIO.search(text) and _RATIO_START.search(text):
                        settings.append(_chunk(n, box, text, f"{mode}-{index}", "Chú thích điểm bắt đầu tối ưu"))
                    continue
                if mode == "normalization" and _ADVANTAGE.search(text) and _NORMALIZE.search(text):
                    settings.append(_chunk(n, box, text, f"{mode}-{index}", "Quy tắc chuẩn hóa"))
                if mode == "trajectory_end" and _CUTOFF.search(text) and _BOOTSTRAP.search(text):
                    settings.append(_chunk(n, box, text, f"{mode}-{index}", "Quy tắc kết thúc rollout"))
                first, _, body = raw.strip().partition("\n")
                if n not in retrieved or not (heading := _ALGORITHM.fullmatch(_clean(first))):
                    continue
                if not names.intersection(re.findall(r"\b[A-Z][A-Z0-9]{2,}\b", heading[2])):
                    continue
                if algorithm := _collect_algorithm(n, box, first, body, blocks[index + 1:], mode):
                    candidates.append(algorithm)
    if len(candidates) != 1 or len(settings) > 3 or any(len(item["content"]) > 1400 for item in settings):
        return None
    first = candidates[0]
    if mode == "reference_ratio":
        settings = [item for item in settings if item["page_start"] == first["page_start"]]
        if len(settings) != 1:
            return None
    first["related"] = [item for item in settings if item["content"] not in first["content"]]
    first["training_question"] = mode
    return first


def _collect_algorithm(n, heading, title, body, blocks, mode):
    box = pymupdf.Rect(heading)
    selected = [title]
    selected.extend(_clean(text) for text in body.splitlines() if text.strip())
    if len(body) <= 1500 and _ADVANTAGE_STEP.search(body) and _SURROGATE_STEP.search(body):
        return _chunk(n, box, "\n".join(selected), mode, "Thuật toán trong PDF")
    for line, raw in blocks:
        if line.x0 < heading.x0 - 4 or line.y0 < heading.y1 or line.y0 - box.y1 > 22:
            break
        if _ALGORITHM.match(_clean(raw)):
            break
        box |= line
        selected.extend(_clean(text) for text in raw.splitlines() if text.strip())
        content = "\n".join(selected)
        if len(content) > 1500:
            break
        if _ADVANTAGE_STEP.search(content) and _SURROGATE_STEP.search(content):
            return _chunk(n, box, content, mode, "Thuật toán trong PDF")
    return None


def _chunk(n, box, content, kind, label):
    return {"page_start": n, "page_end": n, "chunk_id": f"p{n:04d}-training-{kind}",
            "type": "text", "section": label, "content": content, "bbox": list(box), "label": label}


def _clean(raw):
    return " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", unicodedata.normalize("NFKC", raw)).split())
