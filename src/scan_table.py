"""Recover a ruled table from OCR word positions and its caption."""

import math
import re
from functools import lru_cache

import numpy as np
import pymupdf


_VALUE = re.compile(r"^[+−-]?\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?(?:[KMG]|GB|%)?$", re.I)
_CAPTION_OR_FIGURE = re.compile(r"^\s*(?:Table|Figure|Fig\.?)\s+[a-z]?\d+(?:\.\d+)*\s*[:|.]", re.I)
_RULE_ARTIFACTS = {"|", "_", "—", "|_"}


def scanned_table_body(page, record, caption, *, tessdata="", language="eng"):
    """Return ordered OCR rows and the crop for a table above a caption."""
    if page.rotation or not record.get("ocr_words"):
        return None
    caption_box = pymupdf.Rect(caption["bbox"])
    minimum_y = max((region["bbox"][3] for region in record["ocr_regions"]
                     if region["bbox"][3] < caption_box.y0 and _CAPTION_OR_FIGURE.match(region["text"])
                     and pymupdf.Rect(region["bbox"]).x0 < caption_box.x1
                     and pymupdf.Rect(region["bbox"]).x1 > caption_box.x0), default=0)
    rules = _horizontal_rules(page, minimum_y, caption_box.y0)
    nearby = [line for line in rules if caption_box.y0 - line[1] <= 85
              and line[0] < (caption_box.x0 + caption_box.x1) / 2 < line[2]]
    if not nearby:
        return None
    left, _, right = nearby[-1]
    rules = [y for x, y, end in rules if abs(x - left) <= 6 and abs(end - right) <= 6]
    if len(rules) < 2:
        return None

    words = [word for word in record["ocr_words"] if left - 2 <= word[0] < word[2] <= right + 2
             and minimum_y < word[1] < word[3] <= caption_box.y0 + 1
             and word[4] not in _RULE_ARTIFACTS]
    bands = _word_rows(words)
    numeric = [row for row in bands if sum(_cell_value(word) for word in row[1]) >= 2]
    if len(numeric) < 2 or caption_box.y0 - numeric[-1][0] > 32:
        return None
    rows = [numeric[-1]]
    anchors = [(word[0] + word[2]) / 2 for word in rows[0][1] if _cell_value(word)]
    for row in reversed(numeric[:-1]):
        if rows[-1][0] - row[0] > 36:
            break
        positions = [(word[0] + word[2]) / 2 for word in row[1] if _cell_value(word)]
        if sum(any(abs(x - anchor) <= 5 for x in positions) for anchor in anchors) < 2:
            continue
        rows.append(row)
    rows.reverse()
    if len(rows) < 2:
        return None
    first, last = rows[0][0], rows[-1][0]
    headers = [y for y in rules if 1 <= first - y <= 65]
    if not headers:
        return None
    start = max(minimum_y, min(headers) - 13)
    body_rows = [(y, line) for y, line in bands if start <= y <= last + 4]
    typed_groups = _group_labels(rows, rules)
    header = max((y for y, line in body_rows if y < first and len(line) >= 3), default=None)
    bounds = pymupdf.Rect(min(left - 3, caption_box.x0), start, max(right + 3, caption_box.x1), caption_box.y1 + 2)
    bounds &= page.rect
    packs = _language_packs(tessdata, language) if tessdata else ()
    corrections = _localized_corrections(page, bounds, body_rows, tessdata, language, packs) if packs else {}
    typical_cells = sorted(_line_cells(line).count(" | ") for _, line in rows)[len(rows) // 2]
    headings = None
    if header is not None and packs and not typed_groups:
        heading_line = next(line for y, line in body_rows if y == header)
        if _line_cells(heading_line).count(" | ") < typical_cells:
            headings = _localized_headings(page, left, right, header, rows, rules, typical_cells, tessdata, language, packs)
    lines = []
    for y, line in body_rows:
        line = [(*word[:4], corrections.get(tuple(word), word[4])) for word in line]
        if y in typed_groups:
            name, x = typed_groups[y]
            lines.append(f"{name} | " + _line_cells(word for word in line if word[0] >= x - 4))
        else:
            text = _line_cells(line)
            if y == header and headings:
                text = " | ".join(headings)
            elif y == header and typed_groups:
                text = "Group | " + text
            elif y < first and len(line) >= 2 and 0 < text.count(" | ") < typical_cells:
                text = "Tiêu đề OCR một phần, đối chiếu thứ tự cột trong ảnh: " + text
            lines.append(text)
    if not lines:
        return None
    return "\n".join(lines), list(bounds), len(corrections)


def _language_packs(tessdata, language):
    from src.scan_ocr import ocr_fingerprint

    packs = ocr_fingerprint(tessdata, language)["packs"]
    return tuple(packs.items()) if packs and all(packs.values()) else ()


def _localized_corrections(page, bounds, rows, tessdata, language, packs):
    cap = max(1, int(72 * math.sqrt(3_000_000 / bounds.get_area())))
    if cap <= 200:
        return {}
    local_words = []
    for dpi in (200, 280):
        dpi = min(dpi, cap)
        pix = page.get_pixmap(dpi=dpi, clip=bounds, alpha=False)
        try:
            words = _ocr_crop(pix.tobytes("png"), dpi, tessdata, language, packs)
        except Exception:
            # Keep the OCR already stored in the index when the secondary read fails.
            return {}
        local_words.append([(x + pix.x * 72 / dpi, y + pix.y * 72 / dpi, value) for x, y, value in words])

    corrections = {}
    for _, line in rows:
        for word in line:
            if not _VALUE.fullmatch(word[4]):
                continue
            x, y = (word[0] + word[2]) / 2, (word[1] + word[3]) / 2
            votes = []
            for detected in local_words:
                matches = [(abs(xx - x) + 2 * abs(yy - y), value) for xx, yy, value in detected
                           if abs(xx - x) <= 7 and abs(yy - y) <= 4]
                if matches:
                    votes.append(min(matches)[1])
            if len(votes) == 2 and votes[0] == votes[1] and votes[0] != word[4] and _VALUE.fullmatch(votes[0]):
                corrections[tuple(word)] = votes[0]
    return corrections


def _localized_headings(page, left, right, header, rows, rules, count, tessdata, language, packs):
    """Read incomplete headers cell by cell when the scan has vertical dividers."""
    first, last = rows[0][0], rows[-1][0]
    pixel = page.get_pixmap(dpi=144, clip=(left, first, right, last), colorspace=pymupdf.csGRAY, alpha=False)
    luminance = np.frombuffer(pixel.samples, dtype=np.uint8).reshape(pixel.height, pixel.width)
    dark_columns = np.flatnonzero((luminance < 180).mean(axis=0) >= 0.85)
    splits = []
    for edges in np.split(dark_columns, np.flatnonzero(np.diff(dark_columns) > 1) + 1):
        if len(edges):
            x = float((pixel.x + edges.mean()) / 2)
            if left + 4 < x < right - 4:
                splits.append(x)
    if len(splits) != count:
        return None
    columns = list(zip([left, *splits], [*splits, right]))
    reference = max((line for _, line in rows), key=lambda words: sum(_cell_value(word) for word in words))
    values = [(word[0] + word[2]) / 2 for word in reference if _cell_value(word)]
    if len(values) != count or not all(x0 < center < x1 for (x0, x1), center in zip(columns[1:], values)):
        return None
    before = [y for y in rules if header - 15 < y < header]
    after = [y for y in rules if header < y <= first]
    if not before or not after:
        return None
    top, bottom = max(before) + 0.5, min(after) - 0.5
    if bottom - top < 5 or last - first < 15:
        return None
    titles = []
    for x0, x1 in columns:
        if x1 - x0 < 8:
            return None
        pix = page.get_pixmap(dpi=360, clip=(x0 + 1, top, x1 - 1, bottom), alpha=False)
        try:
            words = _ocr_crop(pix.tobytes("png"), 360, tessdata, language, packs)
        except Exception:
            return None
        title = " ".join(word for _, _, word in words).strip()
        if not title or len(title) > 45:
            return None
        titles.append(title)
    return titles


@lru_cache(maxsize=16)
def _ocr_crop(png, dpi, tessdata, language, _traineddata_hashes):
    pix = pymupdf.Pixmap(png)
    pix.set_dpi(dpi, dpi)
    data = pix.pdfocr_tobytes(language=language, tessdata=tessdata)
    with pymupdf.open("pdf", data) as recognized:
        page = recognized[0]
        sx = pix.width / page.rect.width * 72 / dpi
        sy = pix.height / page.rect.height * 72 / dpi
        return tuple(((x0 + x1) / 2 * sx, (y0 + y1) / 2 * sy, word)
                     for x0, y0, x1, y1, word, *_ in page.get_text("words"))


def _horizontal_rules(page, top, bottom):
    scale = min(2, math.sqrt(3_000_000 / (page.rect.width * (bottom - top))))
    bounds = pymupdf.Rect(page.rect.x0, max(0, math.floor(top * scale) / scale),
                          page.rect.x1, math.ceil(bottom * scale) / scale)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=bounds, colorspace=pymupdf.csGRAY, alpha=False)
    gray = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    rules = []
    for line, row in enumerate(gray < 180):
        changes = np.flatnonzero(np.diff(np.r_[False, row, False]))
        widths = changes[1::2] - changes[::2]
        if not len(widths) or widths.max() < pix.width * 0.24:
            continue
        offset = int(widths.argmax()) * 2
        start, end = changes[offset:offset + 2]
        y = (pix.y + line) / scale
        if not rules or y - rules[-1][1] > 2:
            rules.append((float(pix.x + start) / scale, y, float(pix.x + end) / scale))
    return rules


def _word_rows(words):
    rows = []
    for word in sorted(words, key=lambda w: (w[1] + w[3], w[0])):
        y = (word[1] + word[3]) / 2
        if not rows or y - rows[-1][0] > 4:
            rows.append((y, [word]))
        else:
            rows[-1][1].append(word)
    return [(y, tuple(sorted(line, key=lambda w: w[0]))) for y, line in rows]


def _cell_value(word):
    return bool(_VALUE.fullmatch(word[4].strip("_,;«»")))


def _line_cells(words):
    cells = []
    end = None
    for word in words:
        if end is not None and word[0] - end < 8:
            cells[-1] += " " + word[4]
        else:
            cells.append(word[4])
        end = word[2]
    return " | ".join(cells)


def _group_labels(rows, rules):
    """Use separator rules to bind a left-hand label to repeated row names."""
    groups = [[]]
    for y, words in rows:
        if groups[-1] and any(groups[-1][-1][0] < rule < y for rule in rules):
            groups.append([])
        first_value = next(i for i, word in enumerate(words) if _cell_value(word))
        if first_value == 0:
            return {}
        groups[-1].append((y, words, words[first_value - 1]))
    if len(groups) < 2 or min(map(len, groups)) < 2:
        return {}
    labels = [[word[4].casefold() for _, _, word in group] for group in groups]
    if any(label != labels[0] for label in labels[1:]):
        return {}
    starts = [word[0] for group in groups for _, _, word in group]
    x = min(starts)
    if max(starts) - x > 6:
        return {}
    names = [" ".join(word[4] for _, words, _ in group for word in words if word[2] < x - 4) for group in groups]
    if not all(names) or len(set(names)) != len(groups):
        return {}
    return {y: (name, x) for name, group in zip(names, groups) for y, _, _ in group}
