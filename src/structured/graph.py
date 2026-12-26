"""Neo4j is a derived index. Only active PostgreSQL evidence can be served."""
import atexit
import os
import re
from collections import defaultdict
from functools import lru_cache
from contextlib import contextmanager

from .relation_validator import DIRECT, direct, classify, sentence
from .graph_extract import TYPES, RANGES, compact, norm, uid, edge, TOKEN, LEXICON, entity, plain_terms

LABELS = TYPES | {"Paper", "Author"}
RELATIONS = set(RANGES) | set(DIRECT) | {"CITES", "WRITTEN_BY"}


@lru_cache(maxsize=2)
def _driver(uri, user, password):
    from neo4j import GraphDatabase
    driver = GraphDatabase.driver(uri, auth=(user, password), connection_timeout=3,
                                connection_acquisition_timeout=5, max_transaction_retry_time=4,
                                max_connection_pool_size=4)
    atexit.register(driver.close)
    return driver


@contextmanager
def session():
    if os.getenv("GRAPH_ENABLED","true").lower() not in ("true","1","yes"):
        raise RuntimeError("Knowledge graph is disabled")
    driver = _driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                     os.getenv("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"])
    with driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as s:
        yield s


def health():
    try:
        with session() as s:
            return s.run("RETURN 1 AS ok").single()["ok"] == 1
    except Exception:
        return False


def stats():
    with session() as s:
        return {
            "nodes": {r["type"]:r["n"] for r in s.run(
                "MATCH (n:Research) RETURN n.type AS type,count(*) AS n")},
            "edges": {r["type"]:r["n"] for r in s.run(
                "MATCH (:Research)-[r]->(:Research) RETURN type(r) AS type,count(*) AS n")}
        }


def init(s):
    s.run("CREATE CONSTRAINT research_id IF NOT EXISTS FOR (n:Research) REQUIRE n.id IS UNIQUE").consume()
    s.run("CREATE INDEX research_name IF NOT EXISTS FOR (n:Research) ON (n.normalized_name)").consume()
    for label in sorted(LABELS):
        key = {"Author":"author_id", "Paper":"paper_id"}.get(label,"entity_id")
        s.run(f"CREATE CONSTRAINT dr_{label} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{key} IS UNIQUE").consume()


def paper_node(p):
    return dict(id=p["paper_id"], paper_id=p["paper_id"], type="Paper", label=p["title"],
                title=p["title"], year=p.get("year"), arxiv_id=p.get("arxiv_id"), in_corpus=True,
                normalized_name=norm(p["title"]))


def authors(p):
    for i, author in enumerate(p["authors"] or []):
        name = author if isinstance(author,str) else author.get("name","") if isinstance(author,dict) else ""
        name = compact(name)
        if name:
            key = uid("author", p["paper_id"], i, norm(name))
            target = dict(id=key, author_id=key, type="Author", name=name, label=name,
                          normalized_name=norm(name))
            item = edge(p, target, "WRITTEN_BY", name, "metadata")
            item["props"]["author_order"] = i
            yield item


def replace(tx, p, edges, version):
    """Atomic per-paper replacement; no shared entity or incoming edge is deleted."""
    nodes = defaultdict(dict)
    rels = defaultdict(dict)
    nodes["Paper"][p["paper_id"]] = paper_node(p)
    for item in edges:
        target, pred, props = item["target"], item["predicate"], item["props"]
        label, key = target["type"], target["id"]
        if (props["paper_id"]!=p["paper_id"] or props["revision"]!=p["active_revision"]
                or not props.get("evidence_text") or props.get("verification_status")!="SOURCE_MATCHED"):
            raise ValueError("Invalid edge provenance")
        if label not in LABELS or pred not in RELATIONS:
            raise ValueError("Unsupported graph type")
        if label in TYPES:
            target = dict(target, entity_id=key, canonical_name=target["label"],
                          aliases_normalized=[norm(a) for a in target["aliases"]])
        nodes[label][key] = target
        source = item.get("source")
        if source:
            nodes[source["type"]][source["id"]] = dict(source,entity_id=source["id"],canonical_name=source["label"])
        rels[pred][props["edge_id"]] = dict(source=source["id"] if source else p["paper_id"],
            target=key, props=dict(props, extraction_version=version))
    for label, data in sorted(nodes.items()):
        tx.run(f"""UNWIND $rows AS row MERGE (n:Research {{id:row.id}})
                   SET n:{label}, n += row""", rows=list(data.values())).consume()
    tx.run("MATCH (:Research {id:$pid})-[r]->(:Research) WHERE r.paper_id=$pid DELETE r",
           pid=p["paper_id"]).consume()
    tx.run("MATCH ()-[r:USES_METHOD|EXTENDS|SOLVES|USED_FOR]->() WHERE r.paper_id=$pid DELETE r",
           pid=p["paper_id"]).consume()
    for pred, data in rels.items():
        result = tx.run(f"""UNWIND $rows AS row MATCH (p:Research {{id:row.source}})
                   MATCH (n:Research {{id:row.target}})
                   MERGE (p)-[r:{pred} {{edge_id:row.props.edge_id}}]->(n)
                   SET r += row.props RETURN count(r) AS written""", rows=list(data.values()))
        if result.single()["written"] != len(data):
            raise ValueError("Graph transaction missing edges")


def remove_paper(paper_id, revision):
    from . import db
    with db.connect() as conn:
        inactive = conn.execute("SELECT status='INACTIVE' AS inactive FROM papers WHERE paper_id=%s",
                                (paper_id,)).fetchone()
    with session() as s:
        s.run("""MATCH (:Research)-[r]->(:Research)
                 WHERE r.paper_id=$pid AND r.revision=$rev DELETE r""",
              pid=paper_id, rev=revision).consume()
        if inactive and inactive["inactive"]:
            s.run("MATCH (:Research)-[r:CITES]->(:Research {id:$pid}) DELETE r",pid=paper_id).consume()


def _active(conn, ids):
    return {r["paper_id"]:r for r in conn.execute(
        """SELECT paper_id,title,year,categories,authors,primary_topic,active_revision,graph_status FROM papers
           WHERE paper_id=ANY(%s) AND status='READY' AND active_revision IS NOT NULL""", (list(ids),))}


def _allowed(p, filters):
    f = filters or {}
    return (not f.get("primary_topic") or p["primary_topic"] == f["primary_topic"]) and (
        not f.get("authors") or any(norm(a) in norm(n) for a in f["authors"] for n in p["authors"])) and (
        not f.get("paper_ids") or p["paper_id"] in f["paper_ids"]) and (
        not f.get("categories") or bool(set(f["categories"]).intersection(p["categories"] or []))) and (
        f.get("year_from") is None or (p["year"] and p["year"]>=f["year_from"])) and (
        f.get("year_to") is None or (p["year"] and p["year"]<=f["year_to"]))


def semantic_ok(kind,source,target,props,ch):
    content,quote=compact(ch["content"]),compact(props["evidence_text"])
    start=content.find(quote)
    if start<0 or not quote:
        return False
    if kind in DIRECT:
        context,_,_=sentence(content,start,start+len(quote))
        return (props.get("claim_status")=="ASSERTED" and direct(source,target,kind,ch["section_type"],context)
                and direct(source,target,kind,ch["section_type"],quote))
    if target["type"] not in RANGES[kind]:
        return False
    if props.get("explicit_relation"):
        from .relation_validator import explicit_relations
        return (quote,target["type"],target["label"],kind) in explicit_relations(ch["section_type"],content)
    names=[target["label"],*target.get("aliases",[])]
    alias = props.get("local_alias")
    if alias and alias == "".join(w[0] for w in target["label"].split()).upper():
        names.append(alias)
    if kind == "EVALUATED_ON" and props.get("evaluation_name"):
        from .evaluation import evaluations
        name = props["evaluation_name"]
        known = LEXICON.get(norm(name))
        same_dataset = known and known[0]=="Dataset" and known==LEXICON.get(norm(target["label"]))
        if (not same_dataset and name.casefold() not in {n.casefold() for n in names}) or props.get("claim_status") != "ASSERTED":
            return False
        attrs = {k: props[k] for k in ("result_model","result_metric","result_value") if k in props}
        return (quote,name,attrs) in evaluations(ch["section_type"], content, {name.casefold()})
    if kind == "MENTIONS" and props.get("source_type") == "llm_extraction":
        # Stored labels may use the earlier single-token Markdown normalization.
        # The literal quote was already checked against the original chunk above.
        legacy = re.sub(r"(?<![\w-])(_|\*\*)([^\W_]+(?:-[^\W_]+)*)\1(?![\w-])", r"\2", quote)
        dash = str.maketrans("‐‑–", "---")
        for variant in {legacy, plain_terms(quote), quote}:
            if any(re.search(r"(?<![\w-])" + re.escape(name.translate(dash)) + r"(?![\w-])",
                             variant.translate(dash), re.I) for name in names):
                return True
        # A shared node may acquire another paper's typographic spelling.
        # Compare with the same normalization as its ID, after verifying the raw quote.
        label = norm(target["label"]).translate(dash)
        if label and re.search(r"(?<![\w-])"+re.escape(label)+r"(?![\w-])",
                               norm(plain_terms(quote)).translate(dash)):
            return True
    for name in names:
        for m in re.finditer(r"(?<![\w-])"+re.escape(name)+r"(?![\w-])",quote,re.I):
            if kind=="MENTIONS":
                return True
            actual,state,_=classify(ch["section_type"],target["type"],content,start+m.start(),start+m.end())
            if actual==kind and state==props.get("claim_status","ASSERTED"):
                return True
    return False


def _checked(rows, connection=None, *, include_review=False):
    """Rehydrate quotes and revision links even if Neo4j cleanup was interrupted."""
    from . import db
    if not rows:
        return []
    ids = {r["props"]["paper_id"] for r in rows}
    ids.update(r["dst"]["id"] for r in rows if r["dst"]["type"]=="Paper")
    chunks = [r["props"]["chunk_id"] for r in rows if r["props"].get("chunk_id")]
    from contextlib import nullcontext
    citations = [r["props"]["citation_id"] for r in rows if r["props"].get("citation_id")]
    with (nullcontext(connection) if connection is not None else db.connect()) as conn:
        papers = _active(conn,ids)
        data = {str(c["chunk_id"]):c for c in conn.execute(
            """SELECT c.chunk_id,c.content,c.section_id,c.page_start,c.page_end,c.content_type,
                      s.paper_id,s.revision,s.section_type
               FROM chunks c JOIN sections s USING(section_id) WHERE c.chunk_id=ANY(%s::uuid[])""",
            (chunks,))} if chunks else {}
        refs = {str(c["citation_id"]):c for c in conn.execute(
            """SELECT * FROM citations WHERE citation_id=ANY(%s::uuid[]) AND resolution_status='RESOLVED'""",
            (citations,))} if citations else {}
    result = []
    for r in rows:
        a,b,props = r["src"],r["dst"],r["props"]
        p = papers.get(props["paper_id"])
        if not p or p["graph_status"] not in ("READY","PARTIAL") or props["revision"] != p["active_revision"]:
            continue
        if ((r["kind"] not in DIRECT and props["paper_id"] != a["id"]) or props.get("source_status",props.get("verification_status")) != "SOURCE_MATCHED"):
            continue
        if b["type"]=="Paper" and b["id"] not in papers:
            continue
        quote = props["evidence_text"]
        if r["kind"] in RANGES or r["kind"] in DIRECT:
            c = data.get(props.get("chunk_id"))
            if (not c or c["paper_id"]!=props["paper_id"] or c["revision"]!=props["revision"]
                or str(c["section_id"])!=props["section_id"] or not quote
                or compact(quote) not in compact(c["content"])):
                continue
            supported=semantic_ok(r["kind"],a,b,props,c) and not _type_conflict(r)
            if supported and r["kind"] in RANGES and r["kind"]!="MENTIONS":
                text=compact(c["content"])
                offset=text.find(compact(quote))
                previous=text[:offset].rstrip()[-220:]
                if re.search(r"(?:prior work|in the literature|others reported|previous studies|according to)[^.!?]*[.:]?$",
                             previous,re.I) and not re.search(r"\b(?:we|our)\b",quote,re.I):
                    supported=False
                if r["kind"]=="EVALUATED_ON":
                    if re.search(r"\b(?:train(?:ing)? (?:set|split)|pretrained on|trained on)\b",quote,re.I):
                        supported=False
                    if re.search(r"\b(?:SQuAD|CIFAR|ImageNet)\b",b["label"],re.I) and re.search(
                            re.escape(b["label"])+r"(?:-C\b|\s+v?\d+\.\d+|-\d+K\b)",quote,re.I):
                        supported=False
                    split=re.search(r"\b(test|validation|development|dev) (?:set|split)\b",quote,re.I)
                    props["data_split"]=split[1] if split and len(re.findall(r"\b(?:test|validation|development|dev) (?:set|split)\b",quote,re.I))==1 else None
                    props["experiment_conditions"]=quote if props.get("result_metric") else None
            props["semantic_status"]=("NEEDS_REVIEW" if not supported else
                                      "MENTION_ONLY" if r["kind"]=="MENTIONS" else "SUPPORTED")
            if not supported and not include_review:
                continue
            props.update(page_start=c["page_start"],page_end=c["page_end"],
                         section_type=c.get("section_type"),content_type=c.get("content_type"))
        elif r["kind"] == "CITES":
            ref = refs.get(props.get("citation_id"))
            if (not ref or ref["source_paper_id"]!=a["id"] or ref["revision"]!=props["revision"]
                or ref["target_paper_id"]!=b["id"] or str(ref["source_section_id"])!=props["section_id"]
                or quote!=ref["reference_text"][:800]):
                continue
            props["source_locator"] = ref["source_locator"]
        elif r["kind"] == "WRITTEN_BY":
            order = props.get("author_order",-1)
            if not 0<=order<len(p["authors"]):
                continue
            author = p["authors"][order]
            name = compact(author if isinstance(author,str) else author.get("name",""))
            # Author IDs predate entity-only dash/Markdown normalization.
            import unicodedata
            legacy=re.sub("[‐–−]","-",compact(unicodedata.normalize("NFKC",name)).casefold()).strip(' .,;:“”"')
            if quote!=name or b["id"] not in {uid("author",p["paper_id"],order,x) for x in (norm(name),legacy)}:
                continue
        else:
            continue
        props.setdefault("semantic_status","METADATA")
        props.update(paper_title=p["title"],year=p.get("year"),primary_topic=p.get("primary_topic"))
        if a["type"]=="Paper":
            a.update(p)
            a["label"] = p["title"]
        if b["type"]=="Paper":
            b.update(papers[b["id"]])
            b["label"] = b["title"]
        result.append(r)
    return result


def _type_conflict(row):
    """Suppress clear contradictions in derived labels without deleting raw evidence."""
    node=row["dst"]
    kind=row["kind"]
    if kind not in RANGES:
        return False
    name=plain_terms(node["label"])
    if re.fullmatch(r"(?:the )?(?:model|method|system|dataset|algorithm|approach|framework|experiments?|results?|batch size|learning rate|weight decay|epochs?)(?:\s*[=:]?\s*[\d.]+%?)?|\d+(?:\.\d+)?(?:%| (?:samples|epochs|images))?",name,re.I):
        return True
    if any(norm(name)==norm(a) for a in row.get("src",{}).get("authors",[]) if isinstance(a,str)):
        return True
    if node["type"]=="Model" and re.search(r"\b(?:library|framework|toolkit)$",name,re.I):
        return True
    if node["type"]=="Method" and re.search(r"\b(?:benchmark|dataset)$",name,re.I):
        return True
    if node["type"]=="Task" and re.fullmatch(r"[^,]+, [^,]+,? and [^,]+",name,re.I):
        return True
    quote=plain_terms(row["props"]["evidence_text"])
    prefix=r"(?<![\w-])"+re.escape(name)
    if node["type"]=="Method" and re.fullmatch(r"MSE|RMSE|MAE|(?:root )?mean (?:squared|absolute)(?: L ?\d+)? error",name,re.I):
        return not re.search(prefix+r"(?: \([A-Z]+\))? (?:as (?:the |a |our )?)?(?:training )?(?:loss|objective)\b",quote,re.I)
    if node["type"]=="Model" and re.search(prefix+r"(?:,| is| as) (?:an? |the )?(?:[\w-]+ ){0,5}(?:library|toolkit|software framework)\b",quote,re.I):
        return True
    if kind not in ("PROPOSES","EVALUATED_ON","USES"):
        return False
    if node["type"]=="Dataset":
        return bool(re.search(prefix+r" (?:video )?game(?:[,.;]|$)",quote,re.I))
    if node["type"] in ("Model","Method"):
        return bool(re.search(prefix+r", (?:an? |the )?(?:[\w-]+ ){0,7}"
                              r"(?:library|benchmark|dataset|toolkit)(?:[.,;]| for | featuring | consisting |$)",quote,re.I))
    return False


def _adjacent(ids, limit, kinds=None, direction="both",filters=None):
    from . import db
    if not ids:
        return
    path = {"both":"-[r]-", "incoming":"<-[r]-", "outgoing":"-[r]->"}[direction]
    emitted=offset=0
    with session() as s, db.connect() as conn:
        while True:
            rows = s.run(f"""UNWIND $ids AS id MATCH (n:Research {{id:id}}){path}(other:Research)
                WHERE type(r) IN $kinds
                WITH DISTINCT r ORDER BY r.paper_id, r.edge_id, elementId(r) SKIP $offset LIMIT $cap
                RETURN properties(startNode(r)) AS src, properties(endNode(r)) AS dst,
                       properties(r) AS props,type(r) AS kind""",
                ids=list(ids), kinds=list(kinds or RELATIONS), offset=offset,cap=200).data()
            for row in _checked(rows,conn):
                if filters and not _papers([row],filters,1):
                    continue
                yield row
                emitted+=1
                if limit is not None and emitted>=limit:
                    return
            offset+=len(rows)
            if len(rows)<200:
                return


def experiment_rows(papers):
    """One observation per supported edge. Never join unrelated USES edges."""
    seen=set()
    for r in _adjacent(list(papers),None,["EVALUATED_ON"],"outgoing"):
        p=r["props"]
        pid=r["src"]["id"]
        if pid not in papers or p.get("claim_status")!="ASSERTED":
            continue
        seen.add(pid)
        yield dict(paper=papers[pid],dataset=r["dst"]["label"],**{
            k:p.get(k) for k in ("result_model","result_metric","result_value","data_split",
                                "experiment_conditions","page_start","chunk_id","evidence_text")})
    for pid in papers:
        if pid not in seen:
            yield dict(paper=papers[pid])


def _node(n):
    return {k:n[k] for k in ("id","type","label","in_corpus","aliases","alias_source") if k in n}


def find_entity(name, types=None, limit=20):
    name = norm(name)
    canonical = LEXICON.get(name)
    canonical_id = entity(*canonical)["id"] if canonical else ""
    allowed = LABELS if types is None else set(types)
    if not name or len(name)>500 or not allowed.issubset(LABELS) or not 1<=limit<=100:
        raise ValueError("Invalid graph lookup")
    with session() as s:
        ids = [r["id"] for r in s.run("""MATCH (n:Research)
            WHERE n.type IN $types AND (n.id=$canonical OR n.normalized_name CONTAINS $q OR $q IN coalesce(n.aliases_normalized,[]))
            WITH n, CASE WHEN n.id=$canonical THEN -1 WHEN n.normalized_name=$q OR $q IN coalesce(n.aliases_normalized,[]) THEN 0 ELSE 1 END AS rank
            RETURN n.id AS id ORDER BY rank, n.label,n.id LIMIT $cap""",
            types=list(allowed), q=name, canonical=canonical_id, cap=limit*3)]
    # One valid adjacent edge is required; orphaned entities should not appear.
    found = {}
    for row in _adjacent(ids, max(200,limit*20)):
        for n in (row["src"],row["dst"]):
            found[n["id"]] = _node(n)
    return [found[i] for i in ids if i in found][:limit]


def entities(query,limit=20):
    return find_entity(query,limit=limit)


def neighbors(node_id, depth=1, limit=50, kinds=None, filters=None):
    if not node_id.strip() or len(node_id)>512 or depth not in (1,2) or not 1<=limit<=100:
        raise ValueError("Invalid graph bounds")
    nodes, edges, frontier = {}, {}, {node_id}
    truncated = False
    for _ in range(depth):
        next_ids = set()
        for row in _adjacent(frontier,None,kinds,filters=filters):
            a,b,props,kind = row["src"],row["dst"],row["props"],row["kind"]
            key = a["id"],b["id"],kind
            if key not in edges and (len(edges)>=limit or len(set(nodes)|set(key[:2]))>limit+1):
                truncated = True
                break
            for n in (a,b):
                if n["id"] not in nodes and n["id"] not in frontier:
                    next_ids.add(n["id"])
                nodes[n["id"]] = _node(n)
            rel = edges.setdefault(key, dict(id=props["edge_id"],source=key[0],target=key[1],
                                            type=kind,evidence=[]))
            if not any(i["edge_id"]==props["edge_id"] for i in rel["evidence"]):
                rel["evidence"].append(dict(props,text=props["evidence_text"]))
        frontier = next_ids
        if truncated or not frontier:
            break
    return dict(nodes=list(nodes.values()),edges=list(edges.values()),truncated=truncated)


get_neighbors = neighbors


def _papers(rows, filters, limit, source=None):
    result = {}
    for r in rows:
        p = r["dst"] if r["src"]["id"] == source else r["src"]
        if p["type"]!="Paper" or not _allowed(p, filters):
            continue
        if any(values and r["props"].get(key) not in values for key,values in (
            ("section_id",(filters or {}).get("section_ids")),
            ("section_type",(filters or {}).get("section_types")),
            ("content_type",(filters or {}).get("content_types")))):
            continue
        item = result.setdefault(p["id"],dict(paper_id=p["id"],title=p["title"],year=p["year"],evidence_ids=[]))
        cid = r["props"].get("chunk_id")
        if cid and cid not in item["evidence_ids"]:
            item["evidence_ids"].append(cid)
    return list(result.values())[:limit]


def get_citations(paper_id,direction="outgoing",limit=20):
    if direction not in ("incoming","outgoing","both") or not 1<=limit<=100:
        raise ValueError("Invalid citation query")
    return _papers(_adjacent([paper_id],limit*4,["CITES"],direction),None,limit,paper_id)


def find_related_papers(paper_id, filters=None, limit=20):
    if not 1<=limit<=100:
        raise ValueError("Invalid limit")
    rows = list(_adjacent([paper_id],None,["CITES",*RANGES]))
    entities = {r["dst"]["id"] for r in rows if r["kind"]!="CITES"}
    matches = _adjacent(entities,None,list(RANGES),"incoming",filters)
    from itertools import chain
    return ranked_related(chain((r for r in rows if r["kind"]=="CITES"),
                                (r for r in matches if r["src"]["id"]!=paper_id)),filters,limit,paper_id)


def ranked_related(rows,filters,limit,source=None):
    weights=defaultdict(dict)
    papers={}
    for r in rows:
        match=_papers([r],filters,1,source)
        if not match:
            continue
        p=match[0]
        pid=p["paper_id"]
        entry=papers.setdefault(pid,p)
        for cid in p["evidence_ids"]:
            if cid not in entry["evidence_ids"] and len(entry["evidence_ids"])<8:
                entry["evidence_ids"].append(cid)
        k=r["kind"]
        weights[pid][k,r["dst"]["id"]]=5 if k=="CITES" else 1 if k=="MENTIONS" else 3
    hits=list(papers.values())
    for hit in hits:
        hit.update(relation_status="GRAPH_RELATED",graph_score=sum(weights[hit["paper_id"]].values()))
    return sorted(hits,key=lambda h:(-h["graph_score"],h["paper_id"]))[:limit]


def related_entities(plan,filters,limit,excluded):
    ids={i for c in plan["conditions"] for i in c.get("entity_ids",[c["entity_id"]])}
    rows=_adjacent(ids,None,list(RANGES),"incoming",filters)
    return ranked_related((r for r in rows if r["src"]["id"] not in excluded),filters,limit)


def find_papers_by_method(entity_id,filters=None,limit=20):
    if not 1<=limit<=100:
        raise ValueError("Invalid limit")
    return _papers(_adjacent([entity_id],None,["USES","PROPOSES"],"incoming",filters),filters,limit)


def find_papers_by_dataset(entity_id,filters=None,limit=20):
    if not 1<=limit<=100:
        raise ValueError("Invalid limit")
    return _papers(_adjacent([entity_id],None,["EVALUATED_ON"],"incoming",filters),filters,limit)


def candidates(query,filters=None,limit=20):
    from .graph_query import parse, confirmed
    return confirmed(parse(query),filters,limit)
