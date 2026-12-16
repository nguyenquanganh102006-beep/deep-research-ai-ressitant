"""Recover the layout of numbered tables from their PDF captions."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymupdf


# Restrict Roman labels to uppercase to avoid treating ordinary words as identifiers.
_TABLE_LABEL = r"(?:[a-z]?\d+(?:\.\d+)*|(?-i:[IVXLCDM]{1,12}))"
_QUESTION_TABLE = re.compile(r"\b(?:table|bảng)\s+([a-z]?\d+(?:\.\d+)*)(?![\w]|\.\d)", re.I)
_EXTENDED_QUESTION_TABLE = re.compile(rf"\b(?:table|bảng)\s+({_TABLE_LABEL})(?![\w]|\.\d)", re.I)
_CAPTION = re.compile(rf"^\s*Table\s+({_TABLE_LABEL})\s*[:|.]", re.I)
_FIGURE_CAPTION = re.compile(r"^\s*(?:Figure|Fig\.?)\s+[a-z]?\d+(?:\.\d+)*\s*[:|.]", re.I)
_CONTINUED_CAPTION = re.compile(
    rf"^\s*Table\s+({_TABLE_LABEL})\s*"
    r"(?:\(continued\)|[–—-]\s*continued from (?:the )?previous page\b)",
    re.I,
)
_CONTINUES = re.compile(r"^\s*continued on (?:the )?next page\b", re.I)
_DECIMAL = re.compile(r"(?<![\w.])[+-]?\d+\.\d+%?(?![\w%]|\.\d)")
_WHOLE_TABLE = re.compile(r"\b(?:all datasets|every row|across all|(?:whole|entire) table|toàn bộ bảng)\b", re.I)
_NUMERIC_ROW = re.compile(r"(?:^|\s)[+-]?\d")
_TABLE_NUMBER = re.compile(r"[+−-]?\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?[%†∗*]?")
_ORDINAL = re.compile(r"\b(?:giá trị thứ (?:nhất|hai)|(?:first|second) value)\b", re.I)
_PAIRED_DECIMALS = re.compile(r"\b(\d+\.\d+)/(\d+\.\d+)\b")
_NUMBERS = re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?(?!\w|\.\d)")
_PERCENT_VALUES = re.compile(r"(?<![\w.])([+-]?\d+(?:\.\d+)?)\s*%")
_RATE = r"\d{1,3}(?:[.,]\d{1,8})?"
_RATE_COMPARISON = re.compile(
    rf"^(?:có đúng|(?:is it true that|is))\s+([^%?]+?)\s*\(({_RATE})\s*%\)\s+"
    rf"(cao hơn|thấp hơn|higher than|lower than)\s+([^%?]+?)\s*\(({_RATE})\s*%\)\s+"
    r"(?:theo|trong|in)\s+(?:table|bảng)\s+[a-z]?\d+(?:\.\d+)*\s*(?:không\s*)?\?$",
    re.I,
)
_RATE_ROW = re.compile(rf"([^%]+?)[ \t]+({_RATE})[ \t]*%")
_MONTHS = "january february march april may june july august september october november december".split()


def find_table_evidence(
    pdf_path: Path, question: str, evidence: list[dict[str, Any]], *, search_pdf: bool = False,
    roman_labels: bool = False, scan_pages: list[dict] | None = None, scan_tessdata: str = "", scan_language: str = "eng",
) -> dict[str, Any] | None:
    """Return text with its original row layout when a caption identifies one table."""
    label_pattern = _EXTENDED_QUESTION_TABLE if roman_labels else _QUESTION_TABLE
    numbers = {match.casefold() for match in label_pattern.findall(question)}
    if len(numbers) != 1:
        return None
    number = numbers.pop()
    pages = sorted(
        {page for item in evidence for page in range(item["page_start"], item["page_end"] + 1)}
    )
    with pymupdf.open(pdf_path) as document:
        candidates = _caption_candidates(document, number, pages)
        recovered = search_pdf and not candidates
        if search_pdf and len(candidates) < 2:
            candidates.extend(_caption_candidates(
                document, number, (n for n in range(1, document.page_count + 1) if n not in pages)
            ))
        scanned = [
            (record, region) for record in scan_pages or [] for region in record.get("ocr_regions", [])
            if (search_pdf or record["page_number"] in pages)
            and (match := _CAPTION.match(region["text"])) and match[1].casefold() == number
        ]
        if len(candidates) + len(scanned) != 1:
            return None
        if scanned:
            record, region = scanned[0]
            return _scanned_evidence(document, record, region, question, number, pages, scan_tessdata, scan_language)
        page_number, caption, blocks = candidates[0]
        if search_pdf:
            continuation = _continuation_parts(document, page_number, number)
            if continuation:
                return _continued_table_evidence(
                    document, [(page_number, caption, blocks), *continuation], question, number, pages
                )
        page = document[page_number - 1]
        # Follow closely spaced blocks above the caption. A large gap or a
        # previous caption bounds the table. Skip blocks in other columns.
        left, top, right, bottom = caption[:4]
        for block in sorted(blocks, key=lambda block: block[3], reverse=True):
            x0, y0, x1, y1 = block[:4]
            if y1 > caption[1] or x1 <= left or x0 >= right:
                continue
            if top - y1 > 22 or _CAPTION.match(block[4]) or _FIGURE_CAPTION.match(block[4]):
                break
            top = min(y0, top)
            left, right = min(left, x0), max(right, x1)
        body_rect = pymupdf.Rect(left - 2, top - 2, right + 2, caption[1] - 1) & page.rect
        body = _grouped_table_rows(blocks, body_rect)
        if body is None:
            body = page.get_text("text", clip=body_rect, sort=True).rstrip()
        caption_above = False
        if not _dense_table_rows(page, body_rect):
            below = _table_below_caption(page, caption, blocks)
            if below is not None:
                body_rect, body = below
                caption_above = True
        numeric_rows = sum(
            len(_NUMERIC_ROW.findall(line)) >= 2 for line in body.splitlines()
        )
        if _ORDINAL.search(question):
            body = "\n".join(
                _PAIRED_DECIMALS.sub(
                    r"\1/\2 (giá trị thứ nhất \1, giá trị thứ hai \2)", line
                )
                if len(_NUMERIC_ROW.findall(line)) >= 2
                else line
                for line in body.splitlines()
            )
        caption_text = caption[4].strip()
        if caption_text.endswith("-"):
            continuation = next(
                (block for block in blocks
                 if 0 <= block[1] - caption[3] <= 6
                 and abs(block[0] - caption[0]) <= 3 and abs(block[2] - caption[2]) <= 5
                 and block[4].lstrip()[:1].islower()),
                None,
            )
            if continuation:
                caption_text += "\n" + continuation[4].strip()
                bottom = continuation[3]
        content = f"{caption_text}\n\n{body}"
        if len(content) > 2400:
            content = f"{caption_text}\n\n" + "\n".join(re.sub(r"[ \t]{3,}", "  ", row).strip() for row in body.splitlines())
        if numeric_rows < 2 or len(content) > 2400:
            return None
        return {
            "page_start": page_number,
            "page_end": page_number,
            "chunk_id": f"p{page_number:04d}-table-{number}",
            "section": f"Table {number}",
            "type": "table",
            "content": content,
            "bbox": [body_rect.x0, caption[1], body_rect.x1, body_rect.y1] if caption_above
            else [body_rect.x0, body_rect.y0, body_rect.x1, bottom],
            "body_bbox": list(body_rect),
            **({"caption_above": True} if caption_above else {}),
            "recovered_by_caption": recovered,
        }


def _dense_table_rows(page, bbox):
    from src.scan_table import _word_rows

    rows = []
    for _, words in _word_rows(page.get_text("words", clip=bbox)):
        scores = tuple(word for word in words if _TABLE_NUMBER.fullmatch(word[4]))
        if len(scores) >= 2 and len(scores) >= len(words) / 3:
            rows.append((scores, words))
    for (left, _), (right, _) in zip(rows, rows[1:]):
        if len(left) != len(right):
            continue
        if all(abs((a[0] + a[2]) - (b[0] + b[2])) <= 16 for a, b in zip(left, right)):
            return rows
    return []


def _table_below_caption(page, caption, blocks):
    left, _, right, bottom = caption[:4]
    for block in sorted(blocks, key=lambda item: item[1]):
        x0, y0, x1, y1 = block[:4]
        if y0 < caption[3] or x1 <= left or x0 >= right:
            continue
        if y0 - bottom > 24 or _CAPTION.match(block[4]) or _FIGURE_CAPTION.match(block[4]):
            break
        left, right, bottom = min(left, x0), max(right, x1), max(bottom, y1)
    rect = pymupdf.Rect(left - 2, caption[3] + 1, right + 2, bottom + 1) & page.rect
    if not (rows := _dense_table_rows(page, rect)):
        return None
    rect.y1 = min(rect.y1, max(word[3] for _, words in rows for word in words) + 2)
    return rect, page.get_text("text", clip=rect, sort=True).strip()


def find_table_rate_note(table, question, evidence):
    """Keep a source paragraph that reports rates for the named table rows."""
    table_label = table["section"].removeprefix("Table ").casefold()
    table_body = table["content"].partition("\n\n")[2]
    table_values = set(_NUMBERS.findall(table_body.replace("−", "-")))
    question_key = f" {_table_text_key(question)} "
    requested_rows = []
    for line in table_body.splitlines():
        cells = re.split(r"\s{2,}|\s*\|\s*", line.strip(), maxsplit=1)
        if len(cells) == 2 and f" {_table_text_key(cells[0])} " in question_key:
            row_values = set(_NUMBERS.findall(cells[1].replace("−", "-")))
            if row_values:
                requested_rows.append(row_values)
    if not requested_rows:
        return None
    for item in evidence:
        if item["page_start"] != item["page_end"]:
            continue
        for paragraph in item.get("content", "").split("\n\n"):
            note = paragraph.strip()
            if not note or len(note) > 850:
                continue
            numbers = {match.casefold() for match in _QUESTION_TABLE.findall(note)}
            rates = set(_PERCENT_VALUES.findall(note.replace("−", "-")))
            if (numbers == {table_label} and len(table_values & rates) >= 2
                    and all(row_values & rates for row_values in requested_rows)):
                return dict(item, content=note)
    return None


def compare_table_rates(question: str, table: dict) -> str | None:
    """Verify the two labeled percentage cells before reporting their gap."""
    match = _RATE_COMPARISON.fullmatch(" ".join(question.strip().split()))
    if not match or table.get("parts") or table.get("text_source") == "ocr":
        return None
    first, lhs, operation, second, rhs = match.groups()
    expected = [Decimal(value.replace(",", ".")) for value in (lhs, rhs)]
    if not all(0 <= value <= 100 for value in expected):
        return None
    cells = []
    for line in table["content"].partition("\n\n")[2].splitlines():
        row = _RATE_ROW.fullmatch(line.strip())
        if row and not re.search(r"\s{2,}|\||\t", row[1].strip()):
            cells.append((row[1].strip(), Decimal(row[2].replace(",", "."))))
    chosen = []
    for phrase, target in zip((first, second), expected):
        terms = _comparison_terms(phrase)
        candidates = [(label, value) for label, value in cells if _comparison_terms(label) <= terms]
        if len(candidates) != 1 or candidates[0][1] != target:
            return None
        chosen.append(candidates[0])
    if chosen[0][0] == chosen[1][0]:
        return None
    (first_label, left), (second_label, right) = chosen
    higher = operation.casefold() in {"cao hơn", "higher than"}
    verdict = "Đúng" if (left > right if higher else left < right) else "Không"
    if left == right:
        comparison = "bằng"
    elif left > right:
        comparison = "cao hơn"
    else:
        comparison = "thấp hơn"
    gap = format(abs(left - right).normalize(), "f").replace(".", ",")
    first_value = format(left, "f").replace(".", ",")
    second_value = format(right, "f").replace(".", ",")
    return (f"{verdict}, {first_label} ({first_value}%) {comparison} {second_label} ({second_value}%), "
            f"chênh lệch {gap} điểm phần trăm [Trang {table['page_start']}].")


def _comparison_terms(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\btháng\s+(1[0-2]|[1-9])/((?:19|20)\d{2})\b",
                  lambda match: f"{_MONTHS[int(match[1]) - 1]} {match[2]}", text)
    text = re.sub(r"\bdự báo\b", "forecast", text)
    return set(re.findall(r"\w+(?:-\w+)*", text))


def _scanned_evidence(document, record, caption, question, number, retrieved_pages, tessdata, language):
    from src.scan_table import scanned_table_body

    page_number = record["page_number"]
    if not 1 <= page_number <= len(document):
        return None
    result = scanned_table_body(document[page_number - 1], record, caption, tessdata=tessdata, language=language)
    if result is None:
        return None
    body, bbox, corrections = result
    if _ORDINAL.search(question):
        body = _PAIRED_DECIMALS.sub(r"\1/\2 (giá trị thứ nhất \1, giá trị thứ hai \2)", body)
    content = f"{caption['text']}\n\n{body}"
    if len(content) > 2400:
        return None
    return {"page_start": page_number, "page_end": page_number,
            "chunk_id": f"p{page_number:04d}-table-{number}", "section": f"Table {number}",
            "type": "table", "content": content, "bbox": bbox, "text_source": "ocr",
            "ocr_corrected_cells": corrections,
            "recovered_by_caption": page_number not in retrieved_pages}


def _continuation_parts(document, first_page, number):
    parts = []
    for page_number in range(first_page + 1, document.page_count + 1):
        page = document[page_number - 1]
        blocks = page.get_text("blocks")
        captions = [
            block for block in blocks
            if (match := _CONTINUED_CAPTION.match(block[4])) and match[1].casefold() == number
        ]
        if not captions:
            break
        for caption in captions:
            line = caption[4].strip().splitlines()[0]
            rectangles = page.search_for(line)
            # Some exports put the heading, header and all rows in one text block.
            if len(rectangles) == 1:
                caption = (*rectangles[0], line)
            parts.append((page_number, caption, blocks))
    return parts


def _table_text_key(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def _continued_table_evidence(document, parts, question, number, retrieved_pages):
    """Link numbered continuations with repeated headers and copy named row groups."""
    if _WHOLE_TABLE.search(question) or len({page for page, _, _ in parts}) != len(parts):
        return None
    question_key = f" {_table_text_key(question)} "
    requested_values = set(_DECIMAL.findall(question))
    first_caption = parts[0][1][4].strip()
    headers = None
    selected = []
    labels = set()
    for number_on_page, caption, blocks in parts:
        page = document[number_on_page - 1]
        bottom = min(
            (block[1] for block in blocks if block[1] >= caption[3] and _CAPTION.match(block[4])),
            default=page.rect.y1,
        )
        tables = [
            table for table in page.find_tables().tables
            if caption[3] <= table.bbox[1] < table.bbox[3] <= bottom
        ]
        if len(tables) != 1:
            return None
        table = tables[0]
        rows = table.extract()
        if len(rows) < 2:
            return None
        if number_on_page == parts[-1][0] and any(_CONTINUES.match(cell or "") for cell in rows[-1]):
            return None
        page_headers = [" ".join((value or "").split()) for value in rows[0]]
        if len(page_headers) < 3 or "" in page_headers or len(set(page_headers)) != len(page_headers):
            return None
        if headers is None:
            headers = page_headers
            columns = list(range(len(headers)))
            if requested_values and requested_values.issubset(headers[2:]):
                columns = [0, 1, *(i for i, value in enumerate(headers) if value in requested_values)]
        elif headers != page_headers:
            return None
        lines = []
        for row in rows[1:]:
            label = (row[0] or "").strip()
            key = _table_text_key(label)
            if len(key) < 3 or f" {key} " not in question_key:
                continue
            if "\n" in label or key in labels or any(value is None for value in row):
                return None
            values = [value.splitlines() for value in row[1:]]
            if not values[0] or any(len(column) != len(values[0]) for column in values):
                return None
            labels.add(key)
            for cells in zip(*values):
                values_by_column = [label, *cells]
                lines.append(" | ".join(values_by_column[i].strip() for i in columns))
        if lines:
            table_header = " | ".join(headers[i] for i in columns)
            selected.append({
                "page_start": number_on_page,
                "page_end": number_on_page,
                "chunk_id": f"p{number_on_page:04d}-table-{number}",
                "section": f"Table {number}",
                "type": "table",
                "content": "\n".join([first_caption, table_header, *lines]),
                "bbox": [min(caption[0], table.bbox[0]), caption[1],
                         max(caption[2], table.bbox[2]), table.bbox[3]],
            })
    if not selected or max(len(part["content"]) for part in selected) * len(selected) > 2400:
        return None
    return {
        **selected[0],
        "parts": selected,
        "recovered_by_caption": any(part["page_start"] not in retrieved_pages for part in selected),
    }


def _grouped_table_rows(blocks, body_rect):
    """Read a stacked group label from the block to the left of its rows."""
    blocks = sorted(
        (block for block in blocks if block[6] == 0 and body_rect.contains(pymupdf.Rect(block[:4]))),
        key=lambda block: (block[1], block[0]),
    )
    for header in blocks:
        columns = header[4].strip().splitlines()
        width = len(columns)
        if width < 3:
            continue
        groups = []
        table_blocks = [block for block in blocks if block[1] >= header[3] - 1 and block != header]
        for block in table_blocks:
            values = block[4].strip().splitlines()
            if block[0] < header[0] or len(values) < 2 * width or len(values) % width:
                continue
            rows = [values[start:start + width] for start in range(0, len(values), width)]
            if not all(not _NUMERIC_ROW.match(row[0]) and any(_NUMERIC_ROW.match(cell) for cell in row[1:])
                       and all(_NUMERIC_ROW.match(cell) or cell.casefold() in {"true", "false"} for cell in row[1:])
                       for row in rows):
                continue
            labels = [label[4] for label in table_blocks
                      if label[2] < block[0] and label[1] >= block[1] and label[3] <= block[3]]
            groups.append((" ".join(" ".join(labels).split()), rows))
        group_labels = {label for label, _ in groups}
        if len(groups) < 2 or "" in group_labels or len(group_labels) != len(groups):
            continue
        data_columns = zip(*(row[1:] for _, rows in groups for row in rows))
        if any(len({bool(_NUMERIC_ROW.match(cell)) for cell in column}) > 1 for column in data_columns):
            continue
        row_labels = [[row[0] for row in rows] for _, rows in groups]
        shared_prefix = min(row_labels, key=len)
        if any(labels[:len(shared_prefix)] != shared_prefix for labels in row_labels):
            continue
        lines = ["Group | " + " | ".join(columns)]
        for label, rows in groups:
            lines.extend(" | ".join([label, *row]) for row in rows)
        return "\n".join(lines)
    return None


def _caption_candidates(document, number, pages):
    candidates = []
    for page_number in pages:
        if not 1 <= page_number <= document.page_count:
            continue
        page = document[page_number - 1]
        blocks = page.get_text("blocks")
        for block in blocks:
            match = _CAPTION.match(block[4])
            if match and match[1].casefold() == number:
                candidates.append((page_number, block, blocks))
                if len(candidates) > 1:
                    return candidates
    return candidates
