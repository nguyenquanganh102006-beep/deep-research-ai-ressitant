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

RANKING_NOTICE = ("Chưa thể xếp hạng mô hình. Cần đối chiếu cùng tập dữ liệu, cách chia tập, "
                  "chỉ số và điều kiện đánh giá. Các bài liên quan chỉ dùng để tra cứu.")


def ranking(query):
    q=norm(query)
    return bool(re.search(r"\b(?:tốt nhất|cao nhất|thấp nhất|dẫn đầu|best|highest|lowest|leaderboard)\b",q)
                or re.search(r"\b(?:xếp hạng|rank|top[- ]?\d+)\s+(?:các |những )?(?:mô hình|phương pháp|models?|methods?)\b",q))


NEGATIVE = re.compile(r"\b(?:not|no|never|without|excluding|except|neither|nor|avoid|không|chưa|ngoại trừ|trừ|loại trừ|ko|chẳng)\b|n['’]t\b",re.I)


def notice(plan):
    if plan.get("negative"):
        return "Chưa hỗ trợ xác minh phủ định. Thiếu quan hệ trong đồ thị không chứng minh bài báo không sử dụng thực thể đó."
    if plan.get("ranking"):
        return RANKING_NOTICE
    if plan.get("incompatible"):
        return "Loại thực thể không phù hợp với quan hệ. Dùng dữ liệu và đánh giá trên dữ liệu là hai điều kiện khác nhau."
    if plan.get("ambiguous"):
        return "Tên có nhiều nghĩa. Hãy chọn từng quan hệ và thực thể."
    if "unresolved" in plan:
        return "Chưa xác định đủ các điều kiện. Hãy chọn từng quan hệ và thực thể."
    if len(plan.get("conditions",[]))>1:
        return "Điều kiện được xét theo bài báo. Các quan hệ có thể thuộc những thí nghiệm khác nhau."


def parse(query):
    if NEGATIVE.search(query):
        return dict(operator="AND",conditions=[],negative=True)
    if ranking(query):
        return dict(operator="AND",conditions=[],ranking=True)
    names=defaultdict(dict)
    q=norm(query)
    wanted={value for alias,value in LEXICON.items() if alias in q}
    variants=[alias for alias,value in LEXICON.items() if value in wanted]
    for alias,(kind,name) in LEXICON.items():
        node=entity(kind,name)
        names[alias][node["id"]]=node
    with graph.session() as s:
        for row in s.run("""MATCH (n:Research) WHERE n.type IN $types
                AND ($q CONTAINS n.normalized_name OR n.normalized_name IN $variants OR
                     any(a IN coalesce(n.aliases_normalized,[]) WHERE $q CONTAINS a))
                AND EXISTS { (n)--() }
                RETURN n.id AS id,n.type AS type,n.label AS label,n.aliases_normalized AS aliases""",
                types=list(TYPES), q=q, variants=variants):
            canonical=LEXICON.get(norm(row["label"]))
            if canonical and canonical[0]==row["type"]:
                for alias in variants:
                    if LEXICON[alias]==canonical:
                        names[alias][row["id"]]=dict(row)
            for alias in [norm(row["label"]),*(row["aliases"] or [])]:
                names[alias][row["id"]]=dict(row)
    return parse_terms(query,names)


def explicit_condition(predicate, entity_id):
    """Expand a curated entity selected by ID, leaving local ambiguous choices intact."""
    for kind,name in set(LEXICON.values()):
        if entity(kind,name)["id"] == entity_id and kind in RANGES.get(predicate,()):
            matches=parse(name)["conditions"]
            if len(matches)==1 and matches[0]["entity_id"]==entity_id:
                return dict(matches[0],predicate=predicate)
    with graph.session() as s:
        row=s.run("MATCH (n:Research {id:$id}) WHERE EXISTS { (n)--() } RETURN n.type AS kind",
                  id=entity_id).single()
    if not row or row["kind"] not in RANGES.get(predicate,()):
        raise ValueError("Không xác định được thực thể phù hợp với quan hệ đã chọn.")
    return dict(predicate=predicate,entity_id=entity_id)


def parse_terms(query,names):
    q=norm(query)
    if NEGATIVE.search(q):
        return dict(operator="AND",conditions=[],negative=True)
    parts=re.split(r"\s+(?:and|or|và|hoặc)\s+",q)
    op="OR" if re.search(r"\s(?:or|hoặc)\s",q) else "AND"
    if op=="OR" and re.search(r"\s(?:and|và)\s",q):
        return dict(operator=op,conditions=[],ambiguous=q)
    conditions=[]
    inherited=None
    # Verb aliases such as USE and prepositions such as On can also be graph nodes.
    terms = [x for x in names if x and x in q and x not in
             {"on","in","the","are","which","papers","paper","trên","nào","bài","báo","được"}]
    if not terms:
        return dict(operator=op,conditions=[],unresolved=q)
    pattern=re.compile(r"(?<![\w-])(?:"+"|".join(re.escape(x) for x in sorted(terms,key=len,reverse=True))+r")(?![\w-])")
    for part in parts:
        last=0
        found=False
        for m in pattern.finditer(part):
            if any(re.fullmatch(regex,m.group()) for _,regex in VERBS) and part[m.end():].strip(" ?!."):
                continue
            if re.match(r"\s+(?:v(?:ersion)?\s*)?\d+(?:\.\d+)*\b|[.-]\d",part[m.end():]):
                return dict(operator=op,conditions=[],unresolved=part)
            found=True
            choices=names[m.group()]
            canonical=LEXICON.get(m.group())
            if canonical:
                n=entity(*canonical)
                ids={n["id"]} | {k for k,v in choices.items() if v["type"]==canonical[0]
                                 and LEXICON.get(norm(v["label"]))==canonical}
            elif len(choices)!=1:
                return dict(operator=op,conditions=[],ambiguous=m.group())
            else:
                n=next(iter(choices.values()))
                ids={n["id"]}
            verbs=[(v.start(),pred) for pred,regex in VERBS
                   for v in re.finditer(r"\b(?:"+regex+r")\b",part[last:m.start()])]
            if verbs:
                inherited=max(verbs)[1]
            pred=inherited or DEFAULT[n["type"]]
            if n["type"] not in RANGES[pred]:
                return dict(operator=op,conditions=[],incompatible=m.group())
            conditions.append(dict(predicate=pred,entity_id=n["id"],entity_type=n["type"],entity_name=n["label"]))
            if pred=="EVALUATED_ON":
                splits=set(re.findall(r"\b(test|validation|development|dev|train|training)\b(?= (?:split|set)\b|[?!. ]*$)",part))
                if len(splits)>1 or splits.intersection({"train","training"}):
                    return dict(operator=op,conditions=[],unresolved=part)
                if splits:
                    conditions[-1]["data_split"]=splits.pop()
            if len(ids)>1:
                conditions[-1]["entity_ids"]=sorted(ids)
            last=m.end()
        if not found:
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
        ids=condition.get("entity_ids",[condition["entity_id"]])
        for r in graph._adjacent(ids,None,[kind],"incoming",filters=filters):
            p,e,props=r["src"],r["dst"],r["props"]
            if condition.get("data_split") and condition["data_split"]!=(props.get("data_split") or "").casefold():
                continue
            if (p["type"]!="Paper" or r["kind"]!=kind or e["id"] not in ids
                    or not graph._papers([r],filters,1) or not props.get("chunk_id")):
                continue
            if e["type"] not in RANGES[kind] or props.get("semantic_status")=="NEEDS_REVIEW":
                continue
            if kind!="MENTIONS" and props.get("claim_status")!=("BASELINE" if kind=="BASELINE" else "ASSERTED"):
                continue
            if i in matches[p["id"]] and (not props.get("result_metric") or matches[p["id"]][i].get("result_metric")):
                continue
            matches[p["id"]][i] = dict(predicate=kind,entity=e["label"],entity_id=e["id"],condition_index=i,
                paper_id=p["id"],title=p["title"],year=p.get("year"),**{k:props.get(k) for k in
                ("revision","chunk_id","section_id","page_start","evidence_text","source_status","claim_status",
                 "semantic_status","result_model","result_metric","result_value","data_split","experiment_conditions")})
    results=[]
    for pid,by_index in sorted(matches.items()):
        if plan["operator"]=="AND" and len(by_index)!=len(conditions):
            continue
        relations=list(by_index.values())
        results.append(dict(paper_id=pid,title=relations[0]["title"],year=relations[0]["year"],
                            relation_status="GRAPH_CONFIRMED",matched_relations=relations,
                            evidence_ids=list(dict.fromkeys(r["chunk_id"] for r in relations))))
    results.sort(key=lambda h:(-len(h["matched_relations"]),
                                -sum(bool(r.get("result_metric")) for r in h["matched_relations"])))
    return results[:limit]
