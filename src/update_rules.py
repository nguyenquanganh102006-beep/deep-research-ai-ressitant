import re


def focus_update_rules(question, chunks):
    """Keep named algorithm updates together when a long introduction consumes the budget."""
    terms = set(re.findall(r"[a-z][a-z0-9-]{2,}", question.lower()))
    terms -= {"the", "for", "formula", "equation", "algorithm", "update", "math"}
    result = []
    for item in chunks:
        text = item["content"]
        for header in re.finditer(r"(?im)^[*# ]*algorithm[* ]+\d+.*$", text):
            if not terms.intersection(re.findall(r"[a-z][a-z0-9-]{2,}", header[0].lower())):
                continue
            excerpt = text[header.start():header.start()+1500]
            if excerpt.count("←") >= 2:
                # PDF extraction splits fractional superscripts into bracketed glyphs.
                excerpt = re.sub(r"_?\[([−-]?)\]_?\s*\[(\d+)\]\s*_?\[/\]_?\s*\[(\d+)\]",
                                 r"^{\1\2/\3}", excerpt)
                item = dict(item, content=excerpt)
                break
        result.append(item)
    return result
