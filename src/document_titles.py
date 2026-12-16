"""Read display titles from the start of the existing local extraction."""
import re
from pathlib import Path


def document_title(directory, metadata):
    title = metadata.get("title")
    if title:
        return title.strip()
    try:
        with (directory / "parsed.md").open(encoding="utf8") as stream:
            front = stream.read(1400).split("<!-- Page 2")[0]
    except OSError:
        front = ""
    heading = re.search(r"(?m)^#{1,4} +(.+(?:\n#{1,4} +.+)*)", front)
    if heading and heading.start() < 250:
        text = re.sub(r"(?<=\w)#{2,} +", "", heading[1])
        text = " ".join(re.sub(r"[#*]", "", text).split())
        if text and not re.match(r"^(?:abstract|introduction|\d+\.? +introduction)\b", text, re.I):
            return text[:220]
    return None


def filename_label(metadata):
    stem = Path(metadata.get("filename") or "Tài liệu").stem
    return re.sub(r"[_-]+", " ", stem).strip()
