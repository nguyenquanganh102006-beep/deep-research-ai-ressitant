"""Extract explicit paper evaluations, keeping literal source offsets."""
import re

from .relation_validator import status

_NAME = r"[A-Z][\w+-]*(?: [A-Z][\w+-]*){0,3}"
_SUFFIX = r"(?i:data ?sets?|benchmarks?|corpus|database)"
_ITEM = re.compile(r"(?:(?i:the|both) )?(?P<name>" + _NAME + r")(?: (?P<suffix>" + _SUFFIX + r"))?(?![\w-])")
_ACTION = re.compile(
    r"\bwe (?:(?:also |further )?(?:evaluate|evaluated|test|tested|benchmark|experiment)"
    r"(?: [\w+-]+){0,7}|(?:conduct|perform|ran|have done)(?:ed)? (?:extensive )?experiments) on ", re.I)
_SCORE = re.compile(
    r"\b(?:Our |our )(?P<model>[A-Z][\w+-]*) (?:achieves?|obtains?|scores?) "
    r"(?:(?P<metric>accuracy|F1(?:-score)?|BLEU|mAP|AUC|precision|recall|RMSE) (?:of )?)?"
    r"(?P<score>\d{1,4}(?:\.\d+)?%?)"
    r"(?: (?P<after>accuracy|F1(?:-score)?|BLEU|mAP|AUC|precision|recall|RMSE))? on ")
_LIST = re.compile(r" *(?:, (?:and )?| and )")
_CONTEXT = re.compile(r"(?:\b(?:train(?:ed|ing)?|pretrain\w*|instead|except|unlike|previous|prior|others|hardware)\b|;)", re.I)

_TEST = re.compile(
    r"\bwe (?:(?:also|further|then|first|experimentally) )?"
    r"(?:evaluat(?:e|ed)|test(?:ed)?|experiment|validat(?:e|ed)|(?:conduct|perform)(?:ed)? (?:extensive )?experiments)"
    r"(?= )(?P<object>[^.!?;:]{0,105}?) on (?:the )?", re.I)
_RESULT = re.compile(
    r"\b(?P<model>[A-Z][\w-]{2,60}) (?:achieves|obtains|scores) "
    r"(?P<score>\d{1,3}(?:\.\d+)?%?) (?P<metric>accuracy|F1(?:-score)?|BLEU|mAP|AUC|nDCG@\d+|RMSE)"
    r" on (?:the )?")


def explicit_evaluations(section, text):
    """Use known dataset names only. Keep the literal sentence for revalidation."""
    from .graph_extract import LEXICON, TOKEN, norm
    if section in ("RELATED_WORK","REFERENCES"):
        return
    for quote in re.split(r"(?<=[.!?])\s+",text):
        if len(quote)>1200 or " on " not in quote:
            continue
        clean = quote.replace("_","").replace("**","")
        clean = re.sub(r"\([^()]{1,80}et al\.,? (?:19|20)\d{2}[^()]{0,20}\)", "", clean)
        clean = re.sub(r", trained (?:with|using) [^,.;]{1,75},", "", clean, flags=re.I)
        clean = re.sub(r"\btraining (?=methods?\b|algorithms?\b|strategies\b)","",clean,flags=re.I)
        clean = re.sub(r"\bon (?:different|various|multiple) (?:architectures|models|networks) on ", "on ", clean, flags=re.I)
        clean = re.sub(r"\bbased on (?:the )?(?=[A-Z][\w-]+ benchmark\b)", "on ", clean)
        if status(section,clean)!="ASSERTED" or _CONTEXT.search(clean):
            continue
        score = _RESULT.search(clean)
        passive = re.search(r"\b(?:experiments (?:are|were) (?:conducted|performed)|our (?:approach|method|model) (?:is|was) (?:tested|evaluated)) on (?:the )?",clean,re.I)
        action = score or passive or _TEST.search(clean)
        if not action:
            continue
        props = {}
        if score:
            model=score["model"]
            if (model.lower() in {"our","ours","model","method","this","that","which","approach","system"}
                    or re.search(r"\b(?:baseline|reported|published|existing|compared)\b",clean,re.I)
                    or re.search(r"\[\d+\]",clean[:score.start()])):
                continue
            props=dict(result_model=model,result_metric=score["metric"],result_value=score["score"])
        elif not passive and re.search(r"\b(?:based|focus|tune|tuned|fine-tuned|training|learned|built|using data|on)\b",action["object"],re.I):
            continue
        pos=action.end()
        for _ in range(8):
            match=TOKEN.match(clean,pos)
            if not match or LEXICON[norm(match[0])][0]!="Dataset":
                break
            rest=clean[match.end():]
            if re.match(r"(?:\.\d|[-+]\w| (?:v?\d+(?:\.\d+)?|validation only|pretraining|train(?:ing)?)\b)",rest,re.I):
                break
            if score and re.match(r"(?:/|,? (?:and|or)\b|, [A-Z])",rest):
                break
            yield quote,match[0],props
            sep=re.match(r" *(?:\[\d+\]|\([^()]{1,65}, (?:19|20)\d{2}\))? *(?:, (?:and )?|and |/)(?:the )?",rest)
            if not sep or score:
                break
            pos=match.end()+sep.end()


def evaluations(section, text, datasets):
    """Return the exact sentence, dataset and optional explicitly bound result."""
    yield from explicit_evaluations(section,text)
    for quote in re.split(r"(?<=[.!?])\s+", text):
        if len(quote) > 1200 or " on " not in quote:
            continue
        # Preserve offsets when hiding parenthetical dataset descriptions.
        clean = quote
        for _ in range(2):
            clean = re.sub(r"\([^()]{1,160}\)|\[\d+(?:, \d+)*\]", lambda m: " " * len(m[0]), clean)
        if status(section, quote) != "ASSERTED" or _CONTEXT.search(quote):
            continue
        score = _SCORE.search(clean)
        action = score or _ACTION.search(clean)
        if not action:
            continue
        props = {}
        if score:
            metric = score["metric"] or score["after"]
            if not metric or score["metric"] and score["after"]:
                continue
            props = dict(result_model=score["model"], result_metric=metric, result_value=score["score"])
        starts = [action.end()]
        # A task enumeration can bind each task to its own named dataset.
        if re.match(r"[^:]{0,60}\btasks?: ", clean[action.end():], re.I):
            starts = [m.end() for m in re.compile(r"\bon (?:the )?").finditer(clean, clean.index(":", action.end()))
                      if re.match(_NAME + " " + _SUFFIX, clean[m.end():])]
        for pos in starts:
            candidates = []
            for _ in range(10):
                hit = _ITEM.match(clean, pos)
                if not hit:
                    break
                name = hit["name"]
                if re.match(r"(?:\.\d| (?:v?\d+(?:\.\d+)?|train(?:ing)?|pretraining)\b)",clean[hit.end():],re.I):
                    break
                if name.lower() in {"we","our","the","a","an","cpu","gpu","tpu"}:
                    break
                candidates.append((name, hit["suffix"]))
                pos = hit.end()
                sep = _LIST.match(clean, pos)
                if not sep:
                    break
                pos = sep.end()
            shared = re.match(r"\s+" + _SUFFIX + r"\b", clean[pos:])
            if candidates and candidates[-1][1] and candidates[-1][1].lower().endswith("s"):
                shared = True
            if score and (len(candidates) != 1 or re.match(r"\s*(?:,|and\b)", clean[pos:])):
                continue
            for name, suffix in candidates:
                if suffix or shared or name.casefold() in datasets:
                    yield quote, name, props
