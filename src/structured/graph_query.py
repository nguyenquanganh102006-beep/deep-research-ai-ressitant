"""Deterministic conjunction/disjunction over independently grounded claims."""
import re
from collections import defaultdict

from . import graph
from .graph_extract import LEXICON, RANGES, TYPES, norm, entity

VERBS = (
    ("EVALUATED_ON",r"evaluat(?:e[ds]?|ing)|test(?:ed)? on|đánh giá|thử nghiệm"),
    ("PROPOSES",r"propos(?:e[sd]?)|introduces?|đề xuất|giới thiệu"),
    ("USES",r"uses?|used|using|employs?|sử dụng|dùng|áp dụng"),
    ("ADDRESSES",r"addresses|address|tackle[sd]?|giải quyết"),
    ("MENTIONS",r"mentions?|nhắc tới|đề cập"), ("BASELINE",r"baseline"),
)
DEFAULT = dict(Model="USES",Method="USES",Task="ADDRESSES",Concept="MENTIONS",Dataset="EVALUATED_ON")


def parse(query):
    names=defaultdict(dict)
    for alias,(kind,name) in LEXICON.items():
        node=entity(kind,name)
        names[alias][node["id"]]=node
    with graph.session() as s:
        for row in s.run("""MATCH (n:Research) WHERE n.type IN $types AND EXISTS { (n)--() }
                RETURN n.id AS id,n.type AS type,n.label AS label,n.aliases_normalized AS aliases""",types=list(TYPES)):
            for alias in [norm(row["label"]),*(row["aliases"] or [])]:
                names[alias][row["id"]]=dict(row)
    return parse_terms(query,names)


def parse_terms(query,names):
    q=norm(query)
    parts=re.split(r"\s+(?:and|or|và|hoặc)\s+",q)
    op="OR" if re.search(r"\s(?:or|hoặc)\s",q) else "AND"
    if op=="OR" and re.search(r"\s(?:and|và)\s",q):
        raise ValueError("Use one operator at a time")
    conditions=[]
    inherited=None
    pattern=re.compile(r"(?<![\w-])(?:"+"|".join(re.escape(x) for x in sorted(names,key=len,reverse=True) if x)+r")(?![\w-])")
    for part in parts:
        last=0
        found=False
        for m in pattern.finditer(part):
            found=True
            choices=names[m.group()]
            if len(choices)!=1:
                return dict(operator=op,conditions=[],ambiguous=m.group())
            n=next(iter(choices.values()))
            verbs=[(v.start(),pred) for pred,regex in VERBS
                   for v in re.finditer(r"\b(?:"+regex+r")\b",part[last:m.start()])]
            if verbs:
                inherited=max(verbs)[1]
            pred=inherited or DEFAULT[n["type"]]
            if pred=="USES" and n["type"]=="Dataset":
                pred="EVALUATED_ON"
            conditions.append(dict(predicate=pred,entity_id=n["id"],entity_type=n["type"],entity_name=n["label"]))
            last=m.end()
        if not found and op=="AND":
            return dict(operator=op,conditions=[],unresolved=part)
    return dict(operator=op,conditions=conditions)


def confirmed(plan,filters=None,limit=20):
    if not 1<=limit<=100 or plan["operator"] not in ("AND","OR"):
        raise ValueError("Invalid graph query")
    conditions=plan["conditions"]
    if not conditions:
        return []
    matches=defaultdict(dict)
    for i,condition in enumerate(conditions):
        kind=condition["predicate"]
        if kind not in RANGES:
            raise ValueError("Unsupported predicate")
        for r in graph._adjacent([condition["entity_id"]],None,[kind],"incoming"):
            p,e,props=r["src"],r["dst"],r["props"]
            if (p["type"]!="Paper" or r["kind"]!=kind or e["id"]!=condition["entity_id"]
                    or not graph._papers([r],filters,1) or not props.get("chunk_id")):
                continue
            if kind!="MENTIONS" and props.get("claim_status")!=("BASELINE" if kind=="BASELINE" else "ASSERTED"):
                continue
            matches[p["id"]].setdefault(i,dict(predicate=kind,entity=e["label"],entity_id=e["id"],
                paper_id=p["id"],title=p["title"],year=p.get("year"),**{k:props.get(k) for k in
                ("revision","chunk_id","section_id","page_start","evidence_text","source_status","claim_status")}))
    results=[]
    for pid,by_index in sorted(matches.items()):
        if plan["operator"]=="AND" and len(by_index)!=len(conditions):
            continue
        relations=list(by_index.values())
        results.append(dict(paper_id=pid,title=relations[0]["title"],year=relations[0]["year"],
                            relation_status="GRAPH_CONFIRMED",matched_relations=relations,
                            evidence_ids=list(dict.fromkeys(r["chunk_id"] for r in relations))))
    return results[:limit]
