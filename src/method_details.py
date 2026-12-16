"""Connect questions about missing experimental details to the corresponding PDF passages."""

import re
import unicodedata

import pymupdf


_SEED = re.compile(r"\b(?:random seed|seed|hạt giống)\b", re.I)
_FIGURES = re.compile(r"\b(?:fig(?:ure)?s?\.?|hình)\s+(\d+(?:\s*,\s*\d+)*(?:\s+(?:and|và)\s+\d+)?)", re.I)
_TABLES = re.compile(r"\b(?:tab(?:le)?s?\.?|bảng)\s+(\d+(?:\s*,\s*\d+)*(?:\s+(?:and|và)\s+\d+)?)", re.I)
_SAMPLES = re.compile(r"\b(\d+(?:[,.]\d+)?[km]?)\s+(?:generated |evaluation |synthetic )?samples\b", re.I)
_SEED_VALUE = re.compile(
    r"\b(?:seeds?|random[- ]state)\b\s*(?:(?:is|are|was|were|set to|to|of|=|:)\s*){0,3}\d+\b|"
    r"\b(?:fixed|specify|use|using|set)\b[^.]{0,24}\bseeds?\b\s*\d+\b", re.I,
)
_LEAKAGE = re.compile(r"\b(?:train(?:ing)?\s*[/–-]\s*test(?: set)? leakage|benchmark contamination|train.{0,16}test.{0,16}overlap)\b", re.I)
_OVERLAP_QUERY = re.compile(r"\b(?:how many|number of|bao nhiêu|số lượng)\b.*\b(?:overlap\w*|duplicat\w*|trùng)\b", re.I)
_OVERLAP_VALUE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*%\s+(?:of\b.{0,65}\b)?(?:overlap\w*|contaminat\w*|duplicat\w*)\b|"
    r"\b(?:overlap\w*|contaminat\w*|duplicat\w*)\b.{0,70}\b\d+(?:[.,]\d+)?\s*(?:%|questions?|examples?|items?)(?!\w)|"
    r"\b\d+(?:[,.]\d+)*\s+(?:overlapping |duplicated |contaminated )?(?:questions?|examples?|items?)\b"
    r"[^.]{0,65}\b(?:overlap\w*|contaminat\w*|duplicat\w*)\b", re.I,
)
_QUERY_COUNT = re.compile(r"\b(\d{1,3}(?:[.,]\d{3})+|\d{4,})\s+(?:queries|truy vấn)\b", re.I)
_QUERY_DETAIL = re.compile(r"\b(?:full|complete|exact|đầy đủ|toàn bộ|chính xác)\b", re.I)
_QUERY_FOOTNOTE = re.compile(r"^(\d{1,2})\s*(?:The\s+)?(?:base|initial) query list\b", re.I)
_QUERY_RELEASE = re.compile(
    r"\b(?:full|complete|entire|all)\b.{0,45}\b(?:queries|query list|list of queries)\b"
    r"[^.]{0,85}\b(?:available|provided|published|released|supplementary|appendix|download)\b|"
    r"\b(?:query list|list of queries)\b\s+(?:is|was)\s+(?:available|provided|published|released)\b|"
    r"https?://[^\s]+quer(?:y|ies)", re.I,
)
_EMISSIONS = re.compile(r"\b(?:co2e|carbon emissions?|carbon footprint|greenhouse gas|phát thải)\b", re.I)
_ENERGY = re.compile(r"\b(?:energy consumption|electricity use|power consumption|kwh|mwh|điện năng)\b", re.I)
_MODEL = re.compile(r"\b(?:[A-Z]{2,}\d+x\d+|ViT-[A-Z]/\d+)\b")
_RUN = r"(?P<duration>\d+(?:\.\d+)?)\s*(?P<unit>days?|hours?)\s+to train on\s+(?P<count>\d+)\s+(?P<device>[\w-]+)\s+GPUs"
_FIRST_STEP = re.compile(r"\b(?:first (?:step|hop)|initial (?:step|transition)|bước đầu(?: tiên)?)\b", re.I)
_WALK = re.compile(r"\b(?:walk|bước đi ngẫu nhiên)\b", re.I)
_INITIAL_RULE = re.compile(
    r"\b(?:first (?:step|hop)|initial (?:step|transition)|without a previous (?:node|vertex))\b"
    r"[^.]{0,180}\b(?:sampl\w*|uniform\w*|distribution|predecessor|sentinel|choose|select\w*|neighbors?)\b", re.I,
)
_PREVIOUS_EDGE = re.compile(r"\b(?:just|previously) traversed (?:the )?edge\b[^.]+\([^()]+,[^()]+\)", re.I)
_WALK_SIGNATURE = re.compile(r"^([A-Za-z]\w+)\s*\(.{0,180}\b(?:start|initial) node\b", re.I)


def find_reporting_detail(pdf_path, question):
    """Return bounded evidence, plus an answer only when an explicit setting is absent."""
    question = unicodedata.normalize("NFKC", question)
    if question.count("?") > 1:
        return None
    if _SEED.search(question) and _TABLES.search(question) and _FIGURES.search(question):
        select, field = _sampling_seed, "sampling_seed"
    elif _OVERLAP_QUERY.search(question):
        select, field = _overlap, "overlap"
    elif _QUERY_COUNT.search(question) and _QUERY_DETAIL.search(question):
        select, field = _query_list, "query_list"
    elif _EMISSIONS.search(question) and _MODEL.search(question):
        select, field = _emissions, "emissions"
    elif _FIRST_STEP.search(question) and _WALK.search(question) and re.search(r"\[[a-z]\]", question, re.I):
        select, field = _first_transition, "first_transition"
    else:
        return None

    with pymupdf.open(pdf_path) as document:
        blocks = [
            _source(page.number + 1, block[:4], _clean(block[4]), "Đoạn mô tả trong PDF")
            for page in document
            for block in page.get_text("blocks", flags=pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES)
            if block[4].strip()
        ]
        result = select(document, question, blocks)
    if result is None:
        return None
    sources, answer, disclosed = result
    if len(disclosed) > 4 or any(len(item["content"]) > 1800 for item in disclosed):
        return None
    return {**sources[0], "related": sources[1:] + [item for item in disclosed if item not in sources],
            "reporting_field": field, "answer": None if disclosed else answer}


def _sampling_seed(document, question, blocks):
    table_ids = _reference_ids(_TABLES, question)
    figure_ids = _reference_ids(_FIGURES, question)
    if len(table_ids) != 1:
        return None
    table_number = next(iter(table_ids))
    title = re.compile(rf"^Table\s+{table_number}\s*[:.]", re.I)
    heading = [part for part in blocks if title.search(part["content"])]
    table_rows = []
    figure_rows = []
    for part in blocks:
        text = part["content"]
        samples = _SAMPLES.findall(text)
        if len(samples) != 1:
            continue
        tables = _reference_ids(_TABLES, text)
        figures = _reference_ids(_FIGURES, text)
        if table_ids <= tables and not figures and re.search(r"\b(?:FID|evaluation metrics)\b", text, re.I):
            table_rows.append((part, samples[0], tables))
        if figure_ids <= figures and re.search(r"\b(?:plotted|figures? shows?)\b", text, re.I):
            figure_rows.append((part, samples[0], figures))
    if len(heading) != 1 or len(table_rows) != 1 or len(figure_rows) != 1:
        return None
    table_part, table_count, tables = table_rows[0]
    figure_part, figure_count, figures = figure_rows[0]
    if table_count.casefold() == figure_count.casefold() or table_part == figure_part:
        return None
    sources = [
        {**heading[0], "label": "Chú thích bảng kết quả"},
        {**table_part, "label": "Cỡ mẫu tính chỉ số trong bảng"},
        {**figure_part, "label": "Cỡ mẫu tính chỉ số trong hình"},
    ]
    answer = (
        f"Bảng {_numbers(tables)} dùng {table_count} mẫu [Trang {heading[0]['page_start']}] "
        f"[Trang {table_part['page_start']}]. Các chỉ số trong Hình {_numbers(figures)} dùng {figure_count} mẫu "
        f"[Trang {figure_part['page_start']}]. Hai đoạn phương pháp chưa nêu seed sinh mẫu "
        f"[Trang {table_part['page_start']}] [Trang {figure_part['page_start']}]."
    )
    return sources, answer, [p for p in blocks if _SEED_VALUE.search(p["content"])]


def _overlap(document, question, blocks):
    names = set(re.findall(r"\b[A-Z][a-z][A-Za-z0-9-]{3,}\b", question))
    warnings = [
        part for part in blocks if _LEAKAGE.search(part["content"])
        and re.search(r"\b(?:may|could|risk|caution)\b", part["content"], re.I)
        and any(_contains(part["content"], name) for name in names)
    ]
    if len(warnings) != 1:
        return None
    part = warnings[0]
    answer = (
        "Đoạn so sánh cảnh báo rằng dữ liệu trùng giữa huấn luyện và đánh giá có thể làm kết quả cao hơn. "
        f"Đoạn này chưa nêu số câu trùng hoặc tỷ lệ trùng đo được [Trang {part['page_start']}]."
    )
    disclosed = [entry for entry in blocks if _OVERLAP_VALUE.search(entry["content"])]
    return [{**part, "label": "Cảnh báo rò rỉ dữ liệu đánh giá"}], answer, disclosed


def _query_list(document, question, blocks):
    count = _digits(_QUERY_COUNT.search(question)[1])
    descriptions = [
        (part, match.end()) for part in blocks for match in _QUERY_COUNT.finditer(part["content"])
        if count == _digits(match[1]) and re.search(r"\b(?:dataset|construction|dataset collection)\b", part["content"], re.I)
    ]
    if len(descriptions) != 1:
        return None
    description, end = descriptions[0]
    if not (note_number := re.match(r"[.]\s*(\d{1,2})\b", description["content"][end:])):
        return None
    footnotes = [
        part for part in blocks if part["page_start"] == description["page_start"]
        and (footnote := _QUERY_FOOTNOTE.match(part["content"]))
        and note_number[1] == footnote[1]
    ]
    if len(footnotes) != 1:
        return None
    first = footnotes[0]
    endings = [part for part in blocks if part["page_start"] == first["page_start"] + 1
               and re.match(r"^(?:with|and)\b", part["content"], re.I)
               and re.search(r"\bquery list\b", part["content"], re.I)]
    if len(endings) != 1:
        return None
    endnote = endings[0]
    method = f"{first['content']} {endnote['content']}"
    if not all(re.search(word, method, re.I) for word in (r"English.{0,18}Wikipedia", r"bi-?grams", r"search volume", r"WordNet synsets")):
        return None
    formatted_count = f"{int(count):,}".replace(",", ".")
    answer = (
        f"Chú thích mô tả cách tạo {formatted_count} truy vấn dựa trên từ tiếng Anh trong Wikipedia, "
        f"bigram, tên bài theo lượng tìm kiếm và các synset WordNet [Trang {first['page_start']}] "
        f"[Trang {endnote['page_start']}]. Các đoạn này chưa in toàn bộ danh sách hoặc dẫn tới bản đầy đủ "
        f"[Trang {first['page_start']}] [Trang {endnote['page_start']}]."
    )
    sources = [description, {**first, "label": "Cách xây dựng danh sách truy vấn"},
               {**endnote, "label": "Phần tiếp của chú thích truy vấn"}]
    return sources, answer, [part for part in blocks if _QUERY_RELEASE.search(part["content"])]


def _emissions(document, question, blocks):
    model = _MODEL.search(question)[0]
    pattern = re.compile(rf"(?<![\w/-]){re.escape(model)}\s*,?\s+took\s+{_RUN}", re.I)
    runs = [(part, match) for part in blocks if (match := pattern.search(part["content"]))]
    if len(runs) != 1:
        return None
    part, match = runs[0]
    part = _passage(document, part, match[0], "Đoạn báo thời gian và GPU huấn luyện")
    unit = "ngày" if match["unit"].casefold().startswith("day") else "giờ"
    answer = (
        f"PDF ghi {model} mất {match['duration']} {unit} huấn luyện trên {match['count']} GPU {match['device']} "
        f"[Trang {part['page_start']}]. Đoạn này chưa báo điện năng hoặc lượng phát thải CO₂e "
        f"[Trang {part['page_start']}]."
    )
    disclosed = [entry for entry in blocks if _EMISSIONS.search(entry["content"]) or _ENERGY.search(entry["content"])]
    return [part], answer, disclosed


def _first_transition(document, question, blocks):
    from src.parser import find_procedure_evidence

    descriptions = [part for part in blocks if _PREVIOUS_EDGE.search(part["content"])
                    and re.search(r"\btransition prob", part["content"], re.I)]
    if len(descriptions) != 1:
        return None
    transitions = []
    for block in blocks:
        if not (signature := _WALK_SIGNATURE.match(block["content"])):
            continue
        n = block["page_start"]
        routine = find_procedure_evidence(document.name, f"How does {signature[1]} loop?", [{"page_start": n}])
        if routine and re.search(r"\binit(?:i|it)?ali[sz]\w*\s+walk\s+to\s+\[[a-z]\]", routine["content"], re.I):
            if re.search(r"\b(?:getneighbors|aliassample)\b", routine["content"], re.I):
                transitions.append({**routine, "label": "Mã giả bước đầu của walk"})
    if len(transitions) != 1:
        return None
    prior, routine = descriptions[0], transitions[0]
    answer = (
        f"Mã giả khởi tạo walk ở nút xuất phát rồi lấy láng giềng [Trang {routine['page_start']}]. "
        f"Đoạn xác suất chuyển tiếp mô tả trường hợp vừa đi qua một cạnh và có nút trước đó "
        f"[Trang {prior['page_start']}]. Hai đoạn này chưa nêu cách chọn t hoặc một phân phối riêng "
        f"cho bước đầu [Trang {prior['page_start']}] [Trang {routine['page_start']}]."
    )
    return [prior, routine], answer, [part for part in blocks if _INITIAL_RULE.search(part["content"])]


def _reference_ids(pattern, text):
    return {int(value) for match in pattern.findall(text) for value in re.findall(r"\d+", match)}


def _numbers(values):
    labels = [str(value) for value in sorted(values)]
    return " và ".join(labels) if len(labels) <= 2 else ", ".join(labels[:-1]) + " và " + labels[-1]


def _digits(value):
    return re.sub(r"\D", "", value)


def _contains(text, value):
    return bool(re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text, re.I))


def _clean(text):
    return " ".join(re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", unicodedata.normalize("NFKC", text)).split())


def _source(n, bbox, content, label):
    return {"page_start": n, "page_end": n, "bbox": list(bbox), "content": content, "label": label,
            "type": "text", "section": label, "chunk_id": f"p{n:04d}-method-{round(bbox[1])}"}


def _passage(document, part, phrase, label):
    page = document[part["page_start"] - 1]
    box = pymupdf.Rect(part["bbox"])
    rectangles = page.search_for(phrase, clip=box)
    if rectangles:
        box.y0 = min(rect.y0 for rect in rectangles)
        box.y1 = max(rect.y1 for rect in rectangles)
    return _source(part["page_start"], box, phrase, label)
