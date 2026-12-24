"""Conservative assertion checks over the original sentence, never a model-selected fragment."""
import re

DIRECT = {"USES_METHOD": {("Model","Method")}, "EXTENDS": {("Model","Model"),("Method","Method")},
          "SOLVES": {("Model","Task")}, "USED_FOR": {("Dataset","Task")}}
VERBS = {"USES_METHOD":r"uses|employs|incorporates|is trained with|is trained using", "EXTENDS":r"extends|builds on",
         "SOLVES":r"solves|is designed for", "USED_FOR":r"is used for|is a benchmark for"}
NEG = re.compile(r"\b(?:not|never|no|without|neither|nor|cannot|instead of|rather than|avoid|exclude[ds]?)\b|n['’]t\b",re.I)
FUTURE = re.compile(r"\b(?:future|will|would|could|might|may|intend|plans?|planned|hypothetical|if|propose to|aim to|going to)\b",re.I)
OTHER = re.compile(r'\b(?:previous|prior|earlier|related work|et al|according to|they|others|their work|reported by|quoted|states? that)\b|["“”‘’«»]',re.I)
BASE = re.compile(r"\b(?:as (?:a |the )?(?:comparison )?baseline|baseline (?:model|method)|compare (?:against|with|to))\b",re.I)


def sentence(text, start, end):
    left = max(text.rfind(". ",0,start), text.rfind("? ",0,start), text.rfind("! ",0,start))
    left = left+2 if left >= 0 else 0
    for ending in ('.” ', '." ', '!” ', '?” '):
        pos = text.rfind(ending,left,start)
        if pos>=0:
            left=pos+len(ending)
    stop = re.search(r"[.!?](?:\s|$)",text[end:])
    right = end+stop.start()+1 if stop else len(text)
    return text[left:right], start-left, end-left


def status(section, text):
    if NEG.search(text):
        return "NEGATED"
    if FUTURE.search(text):
        return "HYPOTHETICAL"
    if section in ("RELATED_WORK","REFERENCES") or OTHER.search(text):
        return "ATTRIBUTED"
    if BASE.search(text):
        return "BASELINE"
    return "ASSERTED"


def classify(section,kind,text,start,end):
    quote,a,b = sentence(text,start,end)
    # A parenthesized bibliographic reference after a dataset attributes the dataset,
    # not the authors' own "we evaluate" assertion.
    scope = quote[:b] + re.sub(r"^ (?:dataset )?\([^()]{1,60}et al\.,? (?:19|20)\d{2}[^()]{0,40}\)", "",quote[b:],flags=re.I)
    state = status(section, scope)
    prefix, suffix = quote[:a],quote[b:]
    rel = "MENTIONS"
    if state == "BASELINE" and kind in ("Model","Method") and (
            re.match(r" (?:is |was )?(?:included |used )?as (?:a |the )?(?:comparison )?baseline\b",suffix,re.I)
            or re.search(r"\b(?:baseline|compare against|compare with) $",prefix,re.I)):
        rel = "BASELINE"
    if state == "ASSERTED":
        if kind in ("Model","Method"):
            if re.search(r"\b(?:we|this paper) (?:proposes?|introduces?|presents?|develops?) (?:an? |the )?(?:novel |new )?$",prefix,re.I):
                rel = "PROPOSES"
            elif re.search(r"\b(?:we|our (?:method|model|framework|approach)) (?:uses?|used|employs?|adopts?|utilizes?|appl(?:y|ies)) (?:an? |the )?$",prefix,re.I):
                rel = "USES"
            if rel!="MENTIONS" and re.match(r" [\w-]+",suffix) and not re.match(
                    r" (?:for|to|as|in|that|which|with|and|on|is|from|during|by|model|encoder|algorithm|network|framework|method)\b",suffix,re.I):
                rel = "MENTIONS"
        elif kind=="Dataset" and re.search(
                r"\b(?:we (?:evaluate[ds]?|test(?:ed)?|benchmark(?:ed)?|(?:conduct|perform)(?:ed)? experiments|report results)|our (?:model|method) (?:is|was) (?:evaluated|tested))(?: [\w-]+){0,6} on (?:the )?$",prefix,re.I):
            rel = "EVALUATED_ON"
        elif kind=="Task" and re.search(
                r"\b(?:we|this paper) (?:addresses|address|study|studies|tackles?|focus(?:es)? on|explores?) "
                r"(?:the (?:task|problem) of )?(?:(?:unsupervised|supervised|semi-supervised|personalized|multilingual|zero-shot|few-shot|open-domain|weakly supervised) )?$",prefix,re.I):
            rel = "ADDRESSES"
    if rel=="MENTIONS" and state=="ASSERTED":
        state="UNCERTAIN"
    return rel,state,quote[max(0,a-190):b+170]


def direct(source, target, predicate, section, text):
    if (source["type"],target["type"]) not in DIRECT[predicate] or source["id"]==target["id"]:
        return False
    pattern = (r"(?<![\w-])"+re.escape(source["label"])+r" (?:"
               +VERBS[predicate]+r") (?:the )?"+re.escape(target["label"])+r"(?![\w-])")
    return status(section,text)=="ASSERTED" and bool(re.search(pattern,text,re.I))
