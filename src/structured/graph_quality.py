"""Reconcile estimates within one paper, independently of the generation cache."""
import re
from collections import defaultdict

from .evaluation import evaluations
from .graph_extract import LEXICON, RANGES, compact, edge, entity, norm, plain_terms, uid

_GENERIC = re.compile(
    r"(?:the |our |a |an )?(?:(?:new|recently|proposed|novel|different|general|other|standard|"
    r"existing|various|previous|several|baseline|synthetic|training|test|real|supervised|classical|"
    r"preprocessing|learning|evaluation|deep|neural|surrogate|machine|theoretical|effective) )*"
    r"(?:models?|networks?|tasks?|methods?|algorithms?|frameworks?|approach(?:es)?|methodology|"
    r"data ?sets?|benchmarks?|procedures?|metrics?|results?|experiments?|simulation|nodes?|systems?)", re.I)
_NOISE = re.compile(
    r"\bet al\b|https?://|www\.|\.(?:org|com|net|edu|io)\b|@|�|[=\\]|"
    r"^(?:arrays? of \d+|[\d,]+ (?:cases|images|samples|webpages|sentences|patients)|"
    r"(?:the |first |last )?\d+ (?![a-z]+-)|(?:a |the )?bold value|"
    r"(?:batch size|learning rate|number of|epoch|step size|weight decay|dropout rate)\b.*\d)", re.I)
_YEAR_NAME = re.compile(r"^(?:19|20)\d{2} [A-Z][A-Z0-9-]{2,}\b")
_TOOLS = re.compile(r"(?:PyTorch|TensorFlow|Keras|JAX|OpenCV|scikit-learn|NumPy|SciPy|CUDA|"
                    r".+ (?:library|toolkit|processing unit|code analyzer))", re.I)
_SHORT = re.compile(r"\b([A-Z][\w-]*(?: [\w-]+){1,7}) \(([A-Z][A-Z0-9-]{1,10})\)")
_CITATION = re.compile(r" \[\d+(?:, \d+)*\]$")
_DATA = re.compile(r" (?:data ?set|benchmark)$", re.I)


def definitions(texts):
    by_short = defaultdict(set)
    for text in texts:
        for m in _SHORT.finditer(text):
            words, short = m[1].split(), m[2]
            if norm(short) in LEXICON:
                continue
            for i in range(len(words)-1):
                if "".join(w[0] for w in words[i:]).upper() == short:
                    by_short[short].add(" ".join(words[i:]))
    return {k: next(iter(v)) for k,v in by_short.items() if len(v)==1}


def reconcile(paper, chunks, edges):
    texts = [compact(c["content"]) for c in chunks if c["section_type"] != "REFERENCES"]
    aliases = definitions(texts)
    # Restore a split acronym only when the intact spelling is present in this paper.
    tokens = {word for text in texts for word in re.findall(r"\b[A-Z]{5,}\b", text)}
    split_names = {w: w.replace(" ", "") for text in texts
                   for w in re.findall(r"\b[A-Z]{2,} [A-Z]{2,}\b", text) if w.replace(" ", "") in tokens}
    kinds = defaultdict(set)
    for item in edges:
        node = item["target"]
        if item["predicate"] in RANGES:
            kinds[norm(node["label"])].add(node["type"])
    # Resolve conflicting short-form types from the explicit long form alone.
    alias_types = {v: next(iter(kinds[norm(v)])) for v in aliases.values() if len(kinds[norm(v)]) == 1}
    for item in edges:
        n = item["target"]
        if n.get("alias_source") == paper["paper_id"]:
            for key in n.get("aliases", []):
                if norm(key) not in LEXICON and norm(n["label"]) not in LEXICON:
                    aliases.setdefault(key,n["label"])
    long_names = {norm(v): k for k,v in aliases.items()}
    authors = {norm(a if isinstance(a,str) else a.get("name","")) for a in paper.get("authors") or []}
    pid = paper["paper_id"]
    nodes = {}
    datasets = {k for k,v in LEXICON.items() if v[0]=="Dataset"}
    output = {}

    def target(kind, name):
        short = name if name in aliases else long_names.get(norm(name))
        if short:
            name = aliases[short]
        node = entity(kind, name, pid)
        if kind == "Dataset" and name in split_names.values() and norm(name) not in LEXICON:
            node.update(id=uid(kind, norm(name), pid), aliases=[s for s,v in split_names.items() if v==name],
                        alias_source=pid)
        if short and norm(name) not in LEXICON:
            node.update(id=uid(kind, norm(name), pid), aliases=[short], alias_source=pid)
        return nodes.setdefault(node["id"], node)

    for item in edges:
        p, pred = item["props"], item["predicate"]
        if pred not in RANGES:
            output[p["edge_id"]] = item
            continue
        original = item["target"]
        kind = original["type"]
        raw_name = compact(original["label"])
        name = _CITATION.sub("", plain_terms(raw_name) if pred == "MENTIONS" else raw_name)
        if p["source_type"] == "llm_extraction":
            if (len(name)<2 or not re.search(r"[^\W\d_]", name) or _NOISE.search(_YEAR_NAME.sub("Dataset",name))
                    or norm(name) in authors or _GENERIC.fullmatch(name)
                    or re.search(r"(?:\b(?:months?|epochs?|iterations?)\b.*\d|\d+ (?:months?|epochs?|iterations?))",name,re.I)
                    or "**" in name or name.count("_")>2 or len(name.split())>10):
                continue
            if (pred in ("PROPOSES", "USES") and p["evidence_text"].endswith(original["label"])
                    and re.search(r" [a-z]{1,3}$", name)):
                continue
            if _TOOLS.fullmatch(name):
                kind, pred = "Concept", "MENTIONS"
            elif kind == "Model" and re.search(re.escape(original["label"]) + r" (?:algorithm|procedure)\b", p["evidence_text"], re.I):
                kind = "Method"
            elif _DATA.search(name):
                kind = "Dataset"
            elif re.search(r"\b(?:model|neural network)$", name, re.I) and kind == "Method":
                kind = "Model"
            elif re.search(r"\balgorithm$", name, re.I) and kind == "Model":
                kind = "Method"
            if kind not in RANGES[pred]:
                pred = "MENTIONS"
        if kind == "Dataset":
            name = _DATA.sub("",name)
            if len(name)<2 or _GENERIC.fullmatch(name):
                continue
            datasets.add(name.casefold())
        full = re.fullmatch(r"(.+) \(([A-Z][A-Z0-9-]*)\)",name)
        if full and aliases.get(full[2]) == full[1]:
            name = full[1]
        if kind == "Dataset" and name in split_names:
            name = split_names[name]
        full_name = aliases.get(name, name)
        if kind in ("Model","Method") and alias_types.get(full_name) in ("Model","Method"):
            kind = alias_types[full_name]
        known = LEXICON.get(norm(name))
        if known and known[0] != kind:
            kind, pred = known[0], "MENTIONS"
        if original.get("alias_source") and name == original["label"] and norm(name) not in long_names:
            node = original
        else:
            node = target(kind, name)
        props = dict(p,edge_id=uid(pid,paper["active_revision"],pred,node["id"],p["chunk_id"]))
        if name in aliases and norm(aliases[name]) in LEXICON:
            props["local_alias"] = name
        if pred != item["predicate"]:
            props["claim_status"] = "UNCERTAIN"
        output.setdefault(props["edge_id"],dict(item,props=props,target=node,predicate=pred))

    for ch in chunks:
        if ch["section_type"] in ("REFERENCES","RELATED_WORK"):
            continue
        from .relation_validator import explicit_relations
        for quote,kind,name,pred in explicit_relations(ch["section_type"],compact(ch["content"])):
            item=edge(paper,entity(kind,name),pred,quote,"rule_extraction",ch)
            item["props"]["explicit_relation"]=True
            if pred=="BASELINE":
                item["props"]["claim_status"]="BASELINE"
            output.setdefault(item["props"]["edge_id"],item)
        for quote,name,attrs in evaluations(ch["section_type"], compact(ch["content"]), datasets):
            node = target("Dataset",split_names.get(name,name))
            item = edge(paper,node,"EVALUATED_ON",quote,"rule_extraction",ch)
            props = item["props"]
            props.update(evaluation_name=name, **attrs)
            if attrs:
                props["edge_id"] = uid(props["edge_id"],quote)
            output.setdefault(props["edge_id"], item)
    return list(output.values())
