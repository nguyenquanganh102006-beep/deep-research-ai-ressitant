"""Adaptive explanations for interactive QA. Keep exact lookups on the existing route."""
import json
import re

from src.chat_questions import clean_request
from src.topic_scope import matching_chunks
from src.answer_synthesis import synthesize

LABELS = {"pseudocode": "Mã giả và giải thích", "definition": "Khái niệm", "explain": "Giải thích", "deep": "Phân tích chuyên sâu",
          "compare": "So sánh", "overview": "Tổng quan nghiên cứu"}


def expand_request(question, past):
    """Bind a bare request for more detail to the most recent topic in this thread."""
    more = re.compile(r"(?:hãy )?(?:giải thích|phân tích|nói|trình bày) (?:kỹ|kĩ|sâu|chi tiết|rõ)(?: hơn)?(?: nữa)?(?: đi)?|(?:please )?(?:elaborate|explain in more detail)", re.I)
    if more.fullmatch(clean_request(question)):
        for previous, _, saved in reversed(past):
            if not saved or saved.get("error"):
                break
            if not more.fullmatch(clean_request(previous)):
                return "Giải thích kỹ về " + clean_request(previous)
    return question


_PSEUDO = r"(?:mã giả|ma gia|giả mã|pseudo[ -]?code)"


def algorithm_name(question):
    text = clean_request(question)
    text = re.sub(r"^(?:(?:hãy|viết|cho tôi|cho mình|giải thích|kỹ|chi tiết|về|trình bày|what is|show|give me|write|explain|the)\s+)+", "", text, flags=re.I)
    text = re.sub(r"\s+(?:có|dùng)\s+(?=" + _PSEUDO + r"\b)", " ", text, flags=re.I)
    text = re.sub(r"\s*(?:là gì|như thế nào)$", "", text, flags=re.I)
    text = re.sub(r"\s+(?:từng bước|chi tiết|step by step)$", "", text, flags=re.I)
    text = re.sub(r"\b" + _PSEUDO + r"\b", "", text, flags=re.I).strip()
    return re.sub(r"^(?:(?:của|cho|thuật toán|for|of|the|algorithm)\s+)+", "", text, flags=re.I).strip()


def algorithm_blocks(items, name):
    """Require the requested name in the heading or procedure, not merely the same paper."""
    target = re.compile(r"(?<!\w)" + re.escape(name).replace(r"\ ", r"[\s-]+") + r"(?!\w)", re.I)
    for item in items:
        raw = item["content"].replace("**", "")
        for match in re.finditer(r"(?im)^[ #]*(?:algorithm|procedure|function|pseudocode|thuật toán)\b[^\n]*", raw):
            # PDF paragraph breaks can occur between consecutive algorithm steps.
            body = raw[match.start():]
            end = 0
            for expected, step in enumerate(re.finditer(r"(?m)^[ \t]*(\d+):[^\n]*", body), 1):
                if int(step[1]) != expected or step.start() - end > 500:
                    break
                end = step.end()
            if end:
                body = re.sub(r"\n\s*\n", "\n", body[:end])
            lines = re.split(r"\n\s*\n", body, maxsplit=2)
            block = lines[0] if "\n" in lines[0] else "\n".join(lines[:2])
            if not target.search(block.splitlines()[0]) and not any(
                    target.search(line) and re.search(r"\b(function|procedure)\b", line, re.I)
                    for line in block.splitlines()):
                continue
            if len(block.splitlines()) >= 3 and re.search(r"(?im)^\s*(?:\d+[:.]|input|require|for |while |if |return |←)", block):
                return re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"\1", block).strip(), item
    return "", None


def algorithm_sources(name, base, search, multi, topic=None):
    candidates = list(base)
    if multi and re.fullmatch(r"[\w -]{1,80}", name):
        from contextlib import closing
        from src.library import CORPUS_INDEX, open_snapshot
        if (CORPUS_INDEX / "search.sqlite").is_file():
            with closing(open_snapshot(CORPUS_INDEX / "search.sqlite")) as db:
                rows = matching_chunks(db, f'content:"{name}" AND content:algorithm', 40, topic)
                candidates.extend(json.loads(r[0]) for r in rows)
    _, hit = algorithm_blocks(candidates, name)
    if not hit:
        _, hit = algorithm_blocks(search(f"{name} algorithm pseudocode input output"), name)
    return [hit] if hit else base


def intent(question, *, unmatched=None):
    q = clean_request(question).lower()
    if re.search(r"\b" + _PSEUDO + r"\b", q) and algorithm_name(q) and not re.search(
            r"\b(?:so sánh|đối chiếu|compare|khác nhau|không (?:cần|viết)|định nghĩa mã giả)\b", q):
        return "pseudocode"
    if re.search(r"\b(ngắn gọn|trả lời ngắn|chỉ nêu|briefly|just the|bao nhiêu|mấy (?:giờ|lần|trang)|"
                 r"how (?:many|much)|giá trị (?:của|chính xác)|calculate|tính giá trị|exact value)\b", q):
        return None
    if re.search(r"\b(hơn hay|chênh lệch|cao hơn|thấp hơn|higher than|lower than)\b", q):
        return None
    if re.search(r"\b(?:bảng|table)\s+\w+.*(?:so sánh (?:những )?gì|compare\??$)", q):
        return None
    if re.search(r"\b(so sánh|đối chiếu|khác (?:với|nhau)|khác .+ (?:như thế nào|ở điểm nào)|sự khác biệt|compare|versus|vs|differ(?:ence|ences|s)?|contrast)\b", q):
        return "compare"
    if re.search(r"\b(tổng quan|tổng hợp|điểm qua (?:các |những )?hướng nghiên cứu|tóm tắt (?:nội dung |của )?(?:bài|tài liệu|paper|nghiên cứu|pdf)|summari[sz]e (?:the |this )?(?:study|paper|article)|các hướng nghiên cứu|survey|literature review|overview|state of the art)\b", q):
        return "overview"
    if re.search(r"\b(chi tiết|chuyên sâu|giải thích (?:thật |thật là )?(?:k[ỹĩ](?! thuật(?! toán\b))|sâu|rõ hơn)|từng bước|từng giai đoạn|cặn kẽ|phân tích kỹ|nói rõ hơn|"
                 r"in[ -]depth|in detail|detailed|step.by.step|walk me through)\b", q):
        return "deep"
    if re.search(r"\b(viết tắt|tên đầy đủ|stand for|full name|full form|tác giả|author|mã số)\b", q):
        return None
    if re.search(r"\b(giải thích|tại sao|vì sao|why|phân tích|nguyên lý|cách hoạt động|hoạt động (?:như thế nào|thế nào|ra sao)|nói về|trình bày|mô tả|explain|how does|how do|describe)\b", q):
        return "explain"
    if re.search(r"\b(?:định nghĩa|khái niệm|define)\b", q):
        return "definition"
    if re.search(r"\b(?:là gì|what (?:is|are))\b", q):
        # A standalone term can itself be a concept, e.g. "Hàm mất mát là gì?".
        term = re.sub(r"^(?:what (?:is|are) (?:the |an? )?)| là gì$", "", q)
        if re.fullmatch(r"hàm mất mát|hàm mục tiêu|điều kiện dừng|độ phức tạp|bộ dữ liệu|tập dữ liệu|"
                        r"độ chính xác|learning rate|batch size|loss function|dataset|accuracy|complexity", term):
            return "definition"
        if re.search(r"\b(?:các biến thể|ưu điểm|nhược điểm|ưu nhược điểm|các bước|ứng dụng|công dụng|"
                     r"kiến trúc|cơ chế|vai trò|cách tính|quy trình|hạn chế|đóng góp|điểm mới|"
                     r"architecture|advantages|disadvantages|variants|contributions|limitations|applications)\s+\w", term):
            return "explain"
        if re.search(r"\b(?:table|bảng|hình \d+|figure|equation|phương trình|công thức|độ chính xác|accuracy|"
                     r"score|results?|kết quả|complexity|độ phức tạp|tên|mục đích|đầu vào|đầu ra|datasets?|"
                     r"tham số|giới hạn|input|output|formula|runtime|loss function|hàm mất mát|hàm mục tiêu|"
                     r"điều kiện dừng|stopping condition|bộ dữ liệu|tập dữ liệu|thời gian chạy|giá trị trả về|"
                     r"learning rate|tốc độ học|batch size|kích thước lô|hyperparameters?|parameters?)\b", term):
            return None
        if re.search(r"\b(?:của|of|for|trong bài|theo bài|trong nghiên cứu)\b", term):
            return None
        return "definition"
    return unmatched


def topics(question, mode):
    text = clean_request(question)
    text = re.sub(
        r"^(?:(?:hãy|giúp mình|tại sao|vì sao|why|giải thích|chi tiết|thật|k[ỹĩ] thuật(?! toán\b)|k[ỹĩ]|từng bước|"
        r"điểm qua (?:các |những )?hướng nghiên cứu|so sánh|đối chiếu|giữa|phân tích|nói về|nói rõ hơn|tổng quan|nghiên cứu|các|hướng|về|"
        r"cách hoạt động của|thuật toán|mô hình|khái niệm|định nghĩa|phương pháp|cơ chế|kiến trúc|"
        r"sự khác biệt giữa|what (?:is|are) the differences? between|how (?:does|do)|"
        r"explain|in detail|define|what is|what are|an?|the|compare|contrast|overview of) +)+",
        "", text, flags=re.I)
    text = re.sub(r" (?:là gì|hoạt động (?:như thế nào|ra sao)|work|in detail)$", "", text, flags=re.I)
    text = re.sub(r"^(?:của|of)\s+", "", text, flags=re.I)
    if mode == "compare":
        text = re.sub(r"^" + _PSEUDO + r"(?: của)? ", "", text, flags=re.I)
        text = re.split(r"\s+(?:về|theo|in terms of|based on)\s+", text, maxsplit=1, flags=re.I)[0]
        text = re.sub(r" (?:khác nhau )?(?:như thế nào|thế nào|ở đâu|ở điểm nào|ra sao|differ)$", "", text, flags=re.I)
        parts = re.split(r"\s*,\s*(?:(?:và|and)\s+)?|\s+(?:và|với|khác(?: với)?|differ from|and|with|versus|vs\.?)\s+",
                         text, flags=re.I)
        return [part.strip() for part in parts if part.strip()][:6] or [question]
    text = re.split(r"[,;]|\s+(?:trong|in)\s+(?=\w)", text, maxsplit=1, flags=re.I)[0] or question
    return [re.sub(r" là gì$", "", text, flags=re.I)]


def phrase_evidence(subject, topic=None):
    """Anchor a mixed-language query in literal passages and nearby discussion."""
    from contextlib import closing
    from src.library import CORPUS_INDEX, open_snapshot

    if not re.fullmatch(r"[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){1,4}", subject):
        return []
    words = re.split("[ -]", subject.lower())
    phrase = " ".join(words)
    entries = []
    with closing(open_snapshot(CORPUS_INDEX / "search.sqlite")) as db:
        rows = matching_chunks(db, f'content:"{phrase}"', 16, topic)
        seen = set()
        for raw, in rows:
            item = json.loads(raw)
            paper = item["paper_id"]
            text = item["content"]
            if paper in seen or text.count("[") > 14:
                continue
            match = re.search(r"[\s*_-]+".join(words), text, re.I)
            if not match:
                continue
            mentions = list(re.finditer(r"[\s*_-]+".join(words), text, re.I))
            match = max(mentions, key=lambda m: len(re.findall(r"[a-z]{4,}", text[m.end():m.end()+250])))
            offset = max(0, match.start()-200)
            entries.append(dict(item, content=text[offset:offset+1350]))
            seen.add(paper)
            if len(entries) == 4:
                break
        for anchor in entries[:]:
            neighbors = db.execute(
                "SELECT metadata_json FROM chunks WHERE paper_id=? AND page_start BETWEEN ? AND ? "
                "AND chunk_id<>? ORDER BY page_start,embedding_row LIMIT 24",
                (anchor["paper_id"], anchor["page_start"]-1, anchor["page_start"]+2, anchor["chunk_id"]),
            )
            candidates = [json.loads(raw) for raw, in neighbors]
            candidates = [c for c in candidates if words[-1] in c["content"].lower()
                          and c["content"].count("[") < 12]
            if candidates:
                entries.append(max(candidates, key=lambda c: c["content"].lower().count(words[-1])))
    return entries


def scoped_anchors(anchors, question):
    """Prefer the matching application domain when the question specifies one."""
    qualifier = re.search(r"\b(?:trong|in)\s+([^,;?]{3,70})", question, re.I)
    if not qualifier or len({a["paper_id"] for a in anchors}) <= 1:
        return anchors
    from src.embeddings import embed_query, embed_passages
    from src.library import corpus_record
    papers = list(dict.fromkeys(a["paper_id"] for a in anchors))
    records = [corpus_record(k) or {} for k in papers]
    summaries = [r.get("title", "") + " " + (r.get("abstract") or "")[:420] for r in records]
    scores = embed_passages(summaries) @ embed_query(qualifier[1])
    ranked = sorted(zip(papers, scores), key=lambda pair: -pair[1])
    kept = {paper for paper, score in ranked if ranked[0][1] - score < .035}
    return [a for a in anchors if a["paper_id"] in kept]


def domain_passages(question, subject, topic=None):
    """Require both a short term and explicit domain vocabulary in the same passage."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{1,10}", subject):
        return []
    domains = (
        (r"đồ thị|graphs?|duyệt đỉnh", ("graph", "vertices", "vertex")),
        (r"xử lý tín hiệu|signal processing", ("signal", "frequency", "spectrum")),
        (r"xử lý ngôn ngữ|nlp", ("language", "linguistic", "text")),
        (r"thị giác máy tính|computer vision", ("image", "vision", "visual")),
    )
    words = next((terms for pattern, terms in domains
                  if re.search(r"\b(?:" + pattern + r")\b", question, re.I)), None)
    if not words:
        return []
    from contextlib import closing
    from src.library import CORPUS_INDEX, open_snapshot
    if not (CORPUS_INDEX / "search.sqlite").is_file():
        return []
    query = f'content:"{subject}" AND (' + " OR ".join(f"content:{w}" for w in words) + ")"
    with closing(open_snapshot(CORPUS_INDEX / "search.sqlite")) as db:
        rows = matching_chunks(db, query, 12, topic)
        results = []
        for raw, in rows:
            item = json.loads(raw)
            text = item["content"]
            match = re.search(r"\b" + subject + r"\b", text, re.I)
            if match and text.count("|") < 25:
                start = max(0, match.start() - 280)
                results.append(dict(item, content=text[start:start+1350]))
    results.sort(key=lambda x: not bool(re.search(r"\(" + subject + r"\)", x["content"], re.I)))
    explicit = {x["paper_id"] for x in results if re.search(r"\(" + subject + r"\)", x["content"], re.I)}
    return [x for x in results if not explicit or x["paper_id"] in explicit][:4]


def gather(question, mode, search, multi=False, *, hints=(), topic=None):
    """Search separately for subtopics and evidence of mechanisms and limitations."""
    base = search(question)
    if not mode:
        return base
    if mode == "pseudocode":
        return algorithm_sources(hints[0] if hints else algorithm_name(question), base, search, multi, topic)
    subjects = list(hints) or topics(question, mode)
    if multi and mode in {"definition", "explain", "deep"}:
        scoped = domain_passages(question, subjects[0], topic)
        if scoped:
            return scoped
    cues = {"definition": ["definition example"], "explain": ["method steps", "applications limitations"],
            "deep": ["architecture method", "equation algorithm", "example limitations"],
            "overview": ["proposed approach", "results challenges"], "compare": ["advantages limitations"]}
    queries = list(subjects)
    if mode in {"explain", "deep", "overview"}:
        queries += [s + " algorithm components model" for s in subjects]
    queries.extend(f"{s} {cue}" for cue in cues[mode] for s in subjects)
    groups = [base] + [search(q) for q in dict.fromkeys(queries) if q and q != question]
    anchors = phrase_evidence(subjects[0], topic) if multi and mode in {"explain", "deep", "overview"} else []
    if anchors:
        scoped = scoped_anchors(anchors, question)
        narrowed = len(scoped) < len(anchors)
        anchors = scoped
        docs = {x["paper_id"] for x in anchors}
        # Retain neighboring methods when they explicitly describe the underlying task.
        key = re.findall(r"[a-zA-Z]{4,}", subjects[0])[-1:]
        def relevant(x):
            text = x["content"].lower()
            return (x["paper_id"] in docs or
                    (not narrowed and key and key[0].lower() in text and
                     re.search(r"\b(?:components|framework|algorithm|modeling)\b", text) and
                     re.search(r"\b(?:the aim of|the goal of|we propose)\b", text)))
        groups = [[x for x in group if relevant(x)] for group in groups]
        groups = [[x] for x in anchors[:5]] + groups
    pool = {}
    for group in groups:
        for item in group:
            pool.setdefault(item["chunk_id"], item)
    # Keep explanatory evidence from the main paper together before adding examples.
    keywords = set(re.findall(r"[a-z]{4,}", " ".join(subjects).lower()))
    chosen = []
    seen = set()
    for group in groups + [list(pool.values())] * 6:
        def score(pair):
            rank, item = pair
            text = item["content"].lower()
            doc = item.get("paper_id") if multi else item["page_start"]
            diversity = 5 if multi and mode == "overview" else 1.5
            if multi and mode in {"explain", "deep"}:
                diversity = -2
            coverage = sum(word in text for word in keywords) / max(1, len(keywords))
            return (4 * coverage + 4 * bool(item.get("focused_prose")) - rank * .65
                    + diversity * (doc not in seen)
                    + 2 * bool(re.search(r"\b(?:method|propose|architecture|consists|steps|algorithm|approach|example|limitations)\b", text))
                    - 6 * bool(re.search(r"(?:\[\d+\].{0,100}, [12]\d{3}|^#+ references)", text))
                    - 3 * (text.count("[") > 12))
        available = [(i, x) for i, x in enumerate(group) if x["chunk_id"] in pool]
        if available:
            _, item = max(available, key=score)
            chosen.append(pool.pop(item["chunk_id"]))
            seen.add(item.get("paper_id") if multi else item["page_start"])
        if len(chosen) == 6:
            break
    if mode in {"deep", "explain"}:
        # Present the process before results tables when explaining how a method works.
        chosen.sort(key=lambda x: not bool(re.search(
            r"\b(?:main components|consists of|following steps|pipeline consists|first step|proposed framework)\b",
            x["content"], re.I)))
    return chosen


def focused_pdf(question, evidence, path):
    """Preserve numbered PDF regions for explanatory questions as well."""
    if not re.search(r"\b(?:table|bảng|hình|fig(?:ure)?|algorithm|thuật toán|equation|công thức|phương trình)\s*\(?\d+", question, re.I):
        return evidence
    from general_qa.evidence import collect
    from src.formula_evidence import find_derived_equation
    focus = []
    if re.search(r"equation|công thức|phương trình", question, re.I):
        formula = find_derived_equation(path, question, evidence)
        if formula:
            focus.append(formula)
    else:
        for region in collect(path, question, evidence)[:2]:
            focus.append(dict(page_start=region.page, page_end=region.page, content=region.text))
    return [dict(x, chunk_id=f"pdf-focus-{i}") for i, x in enumerate(focus)] + evidence[:6-len(focus)]
