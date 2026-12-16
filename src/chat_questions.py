"""Conservative handling of short follow-ups within a single conversation."""
import re


def clean_request(text):
    """Trim conversational padding without changing the stored question."""
    text = " ".join(text.strip(" \n.?!").split())
    text = re.sub(r"^(?:please |cho (?:tôi|mình|em) hỏi |bạn có thể |vui lòng )", "", text, flags=re.I)
    return re.sub(r"(?:,? (?:ạ|nhé|nhỉ|vậy|giúp mình|giúp tôi|please))+$", "", text, flags=re.I)


def question_error(text):
    if not any(c.isalnum() for c in text):
        return "Hãy nhập câu hỏi có chữ hoặc số."
    if len(text) > 2000:
        return "Câu hỏi quá dài. Hãy rút gọn còn tối đa 2.000 ký tự."
    return None


_REFERENCE = re.compile(
    r"^((?:(?:how|what|where|why|when) (?:does|is|can|did|was|has) |(?:does|is|can) )?)"
    r"(nó|it|mạng này|mô hình này|thuật toán này)\b", re.I,
)
_DEFINITION = re.compile(
    r"(?:what is (?:an? )?|define |explain |giải thích (?:về )?|còn )?(?:mạng |mô hình |thuật toán |chỉ số |độ đo |thước đo |điểm )?"
    r"([a-z][a-z0-9-]{1,24})(?: là gì| thì sao)?", re.I,
)


def resolve_followup(question, past):
    """Resolve an explicit reference only within the current conversation."""
    question = question.strip()
    ref = _REFERENCE.match(question)
    embedded = re.search(r"\b(?:của |cho |for |of |to )(?P<term>nó|thuật toán này|mô hình này|it)\b", question, re.I)
    if not past or not (ref or embedded):
        return question
    previous, _, saved = past[-1]
    if not saved or saved.get("error"):
        return question
    subject = _DEFINITION.fullmatch(clean_request(previous))
    term = subject[1] if subject else saved.get("subject")
    if not term:
        named = re.fullmatch(r"(?:mã giả|giả mã|độ phức tạp|kiến trúc|ứng dụng|công thức)(?: của)? (?:thuật toán )?([a-z][a-z0-9-]{1,24})(?: là gì)?", clean_request(previous), re.I)
        term = named[1] if named else None
    if not term:
        return question
    if not ref:
        return question[:embedded.start("term")] + term + question[embedded.end("term"):]
    return ref[1] + term + question[ref.end():]


def followup_context(original, resolved, past):
    """Keep the original definition for a follow-up, but search both terms for comparisons."""
    if not past or original.strip() == resolved or re.search(
        r"\b(?:khác|so sánh|với|compare|differ|versus|vs)\b", resolved, re.I
    ):
        return None, []
    match = _REFERENCE.match(original.strip())
    if not match:
        embedded = re.search(r"\b(?:của |cho |for |of |to )(?P<term>nó|thuật toán này|mô hình này|it)\b", original.strip(), re.I)
        if embedded:
            return resolved[embedded.start("term"):].split()[0].strip("?!,."), []
        return None, []
    subject = resolved[match.end(1):].split()[0].strip("?!,.")
    if re.search(r"\b(?:mã giả|giả mã|pseudo[ -]?code|công thức|độ phức tạp|complexity|formula|biến thể|ứng dụng)\b", resolved, re.I):
        return subject, []
    saved = past[-1][2] or {}
    return subject, saved.get("cited_definitions", [])


def names_only(question):
    """Distinguish requests for names from requests to reproduce math."""
    return bool(re.search(r"\b(?:kể tên|liệt kê|which (?:models?|functions?|algorithms?|datasets?)|list|name|(?:hàm|mô hình|phương pháp|thuật toán|bộ dữ liệu|tác giả|kiến trúc)(?: \w+){0,4} nào)\b", question, re.I)
                and not re.search(r"\b(?:như thế nào|thế nào|so sánh|công thức|phương trình|biểu thức|formula|equation|expression|compare)\b", question, re.I))


def omit_inline_assignments(text):
    """Remove an inline function assignment after a named concept in a prose list."""
    return re.sub(r",\s*[^\W\d_]\s*\([^()\n]{1,24}\)\s*=\s*[^,;\n.]{1,100}?(?=,?\s+(?:and|or|và|hoặc)\b|;|\.(?:\s|$))",
                  "", text)
