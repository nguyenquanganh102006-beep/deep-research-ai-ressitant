"""Offline additive KG refinement. No model clients, PDF reads or embeddings."""
import argparse
import gzip
import json
import random
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

from config import DATA_ROOT
from src.structured import db, graph
from src.structured.graph_extract import References, compact, entity, edge, uid, norm, LEXICON, version
from src.structured.graph_quality import reconcile

ROOT=DATA_ROOT/"structured"
BACKUP=ROOT/"pre-refine-26.jsonl.gz"
PLAN=ROOT/"refine-plan.json"
TAG="offline-refine-1"


def dump(path,value):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,default=str,indent=2),encoding="utf8")
    tmp.replace(path)


def snapshot():
    if not BACKUP.exists():
        from scripts.graph_snapshot import backup
        backup(BACKUP)
    counts=Counter()
    seen=set()
    papers={}
    with gzip.open(BACKUP,"rt",encoding="utf8") as f:
        for line in f:
            kind,row=json.loads(line)
            if kind=="edge":
                key=row["props"]["edge_id"]
                if key in seen:
                    raise ValueError("Duplicate edge in snapshot")
                seen.add(key)
                counts[row["kind"]]+=1
            if kind=="paper":
                papers[row["paper_id"]]=row["active_revision"]
    if kind!="done" or counts!=row["edges"] or len(papers)!=row["nodes"]["Paper"]:
        raise ValueError("Incomplete backup")
    return row,papers,sha256(BACKUP.read_bytes()).hexdigest()


def cached(paper,chunks):
    # Read the existing rule cache using the original content signature. Never regenerate it.
    key=sha256((version(False)+"named2"+paper["paper_id"]+paper["active_revision"]).encode())
    for ch in chunks:
        for v in (str(ch["chunk_id"]),ch["section_type"],ch["content"]):
            key.update(v.encode())
    path=DATA_ROOT/"structured"/"graph_cache"/("rules-"+key.hexdigest()+".json")
    if path.is_file():
        return json.loads(path.read_text(encoding="utf8"))


def proposals(conn,s,catalog):
    seen=set()
    for row in s.run("""MATCH (p:Paper)-[r:USES|EVALUATED_ON|ADDRESSES|PROPOSES|BASELINE]->(d)
        RETURN p.id AS pid,type(r) AS pred,d.label AS name,d.type AS t,r.revision AS rev"""):
        seen.add((row["pid"],row["rev"],row["pred"],entity(row["t"],row["name"])["label"]))
    rows=[]
    caches=0
    for i,(pid,p) in enumerate(catalog.items()):
        chunks=conn.execute("""SELECT c.chunk_id,c.section_id,c.content,s.paper_id,s.revision,s.section_type,c.page_start
            FROM sections s JOIN chunks c USING(section_id)
            WHERE s.paper_id=%s AND s.revision=%s AND s.section_type<>'REFERENCES'
            ORDER BY s.section_order,c.chunk_order""",(pid,p["active_revision"])).fetchall()
        prior=cached(p,chunks)
        caches+=int(prior is not None)
        relevant=[c for c in chunks if re.search(r"\b(?:we|our|experiments|this paper|achieves|scores|obtains)\b",c["content"],re.I)]
        by_id={str(c["chunk_id"]):c for c in relevant}
        old=[e for e in prior or [] if e["predicate"] in graph.RANGES and e["props"]["chunk_id"] in by_id
             and e["props"]["revision"]==p["active_revision"] and e["props"]["paper_id"]==pid]
        for item in reconcile(p,relevant,old):
            pred,n,a=item["predicate"],item["target"],item["props"]
            key=(pid,p["active_revision"],pred,n["label"])
            if (pred=="MENTIONS" or key in seen or norm(n["label"]) not in LEXICON
                or a.get("claim_status") not in ("ASSERTED","BASELINE")):
                continue
            ch=by_id[a["chunk_id"]]
            if not graph.semantic_ok(pred,None,n,a,ch) or graph._type_conflict(dict(kind=pred,dst=n,props=a)):
                continue
            seen.add(key)
            rows.append(dict(predicate=pred,target=n,props=a,page=ch["page_start"]))
        if (i+1)%200==0:
            print("Scanned",i+1,"cache",caches,"candidates",len(rows),flush=True)
    return rows,caches


def references(conn,catalog):
    resolver=References(catalog.values())
    changes=[]
    with conn.cursor(name="refs") as cur:
        cur.execute("""SELECT c.* FROM citations c JOIN papers p ON p.paper_id=c.source_paper_id
          AND p.active_revision=c.revision WHERE p.status='READY' AND c.resolution_status<>'RESOLVED'""")
        for r in cur:
            ax,doi,target,state=resolver.resolve(r["reference_text"])
            if not target or target==r["source_paper_id"] or len(r["reference_text"])>1600:
                continue
            t=catalog[target]
            if not ax and not (doi and t.get("doi") and norm(t["doi"])==doi):
                words=norm(r["reference_text"])
                if str(t["year"]) not in words or not any(norm(a).split()[-1] in words for a in t["authors"] if isinstance(a,str) and a.strip()):
                    continue
            item=edge(catalog[r["source_paper_id"]],graph.paper_node(t),"CITES",r["reference_text"][:800],"reference")
            cid=str(r["citation_id"])
            item["props"].update(edge_id=uid("CITES",cid,target),citation_id=cid,section_id=str(r["source_section_id"]))
            item["old_status"]=r["resolution_status"]
            changes.append(item)
    return changes


def current(conn):
    return {p["paper_id"]:p for p in conn.execute("""SELECT paper_id,title,authors,year,arxiv_id,doi,active_revision,
        primary_topic FROM papers WHERE status='READY' ORDER BY paper_id""")}


def preview(recheck=False):
    before,revisions,digest=snapshot()
    with db.connect() as conn, graph.session() as s:
        if PLAN.exists() and s.run("MATCH ()-[r]->() WHERE r.refinement=$run RETURN r LIMIT 1",
                                   run=TAG+"-"+digest[:16]).single():
            print("Existing run preserved. Use --apply to resume, --audit to inspect, or --workspace for a new run.")
            return False
        catalog=current(conn)
        if revisions!={k:v["active_revision"] for k,v in catalog.items()}:
            raise ValueError("Snapshot revision mismatch")
        if recheck:
            old=json.loads(PLAN.read_text(encoding="utf8"))
            if old["digest"]!=digest:
                raise ValueError("Preview belongs to another backup")
            rows,caches=[],old["cache_hits"]
            for item in old["rows"]:
                try:
                    validate_rows(conn,[item],catalog)
                except ValueError as exc:
                    print("Excluded",item["props"]["edge_id"],exc)
                else:
                    rows.append(item)
        else:
            rows,caches=proposals(conn,s,catalog)
            rows.extend(references(conn,catalog))
            validate_rows(conn,rows,catalog)
    plan=dict(before=before,digest=digest,cache_hits=caches,counts=Counter(r["predicate"] for r in rows),rows=rows)
    if not rows and PLAN.exists():
        print("No further changes. Preserving previous plan for rollback.")
        return
    dump(PLAN,plan)
    print(plan["counts"],PLAN)
    return True


def audit(label):
    rng=random.Random(20261226)
    sample={}
    counts=Counter()
    types=Counter()
    flags={}
    canonical={}
    source_types=Counter()
    cited=set()
    with db.connect() as conn,graph.session() as s:
        catalog=current(conn)
        result=s.run("""MATCH (a:Research)-[r]->(b:Research)
            RETURN properties(a) AS src,properties(b) AS dst,properties(r) AS props,type(r) AS kind""")
        while batch:=result.fetch(400):
            data=[r.data() for r in batch]
            checked=graph._checked(data,conn,include_review=True)
            valid={r["props"]["edge_id"] for r in checked}
            for r in data:
                p,n,k=r["props"],r["dst"],r["kind"]
                key=p["edge_id"]
                pid=p["paper_id"]
                state=p.get("semantic_status","MISSING_SOURCE")
                if catalog.get(pid,{}).get("active_revision")!=p["revision"]:
                    state="STALE_REVISION"
                elif key not in valid:
                    state="MISSING_SOURCE"
                if state in ("MISSING_SOURCE","STALE_REVISION","NEEDS_REVIEW"):
                    flags[key]=state
                if k=="CITES" and key in valid:
                    cited.add(p["citation_id"])
                source_types[p["source_type"]]+=1
                counts[state]+=1
                if n["type"] in graph.TYPES:
                    known=LEXICON.get(norm(n["label"]))
                    if known and known[0]==n["type"]:
                        target=entity(*known)
                        if target["id"]!=n["id"]:
                            canonical[n["id"]]=target["id"]
                types[k]+=1
                bucket=sample.setdefault(k,[])
                slot=rng.randrange(types[k])
                if slot<12:
                    item=dict(edge_id=key,predicate=k,entity=n["label"],entity_type=n["type"],paper=pid,
                              section=p.get("section_id"),chunk=p.get("chunk_id"),page=p.get("page_start"),
                              evidence=p["evidence_text"],status=state,source=p.get("source_status"),
                              manual_type=None,manual_relation=None)
                    if len(bucket)<12:
                        bucket.append(item)
                    else:
                        bucket[slot]=item
        citations=Counter()
        missing=0
        for row in conn.execute("""SELECT c.citation_id,c.resolution_status FROM citations c JOIN papers p
            ON p.paper_id=c.source_paper_id AND p.active_revision=c.revision WHERE p.status='READY'"""):
            citations[row["resolution_status"]]+=1
            if row["resolution_status"]=="RESOLVED" and str(row["citation_id"]) not in cited:
                missing+=1
        states={r["graph_status"]:r["n"] for r in conn.execute("SELECT graph_status,count(*) AS n FROM papers GROUP BY graph_status")}
        summary=dict(stats=graph.stats(),states=states,semantic=counts,source_types=source_types,
                     canonical_mappings=len(canonical),citations=citations,missing_cites=missing)
    dump(ROOT/(label+"-audit.json"),summary)
    dump(ROOT/(label+"-review.json"),dict(flags=flags,canonical=canonical))
    dump(ROOT/(label+"-sample.json"),sample)
    print(json.dumps(summary))
    return summary


def validate_rows(conn,rows,catalog):
    resolver=References(catalog.values())
    seen=set()
    for r in rows:
        p,n,k=r["props"],r["target"],r["predicate"]
        paper=catalog[p["paper_id"]]
        if p["revision"]!=paper["active_revision"] or p["edge_id"] in seen:
            raise ValueError("Changed revision or duplicate proposal")
        seen.add(p["edge_id"])
        if k=="CITES":
            ref=conn.execute("""SELECT * FROM citations WHERE citation_id=%s AND source_paper_id=%s
                AND revision=%s AND source_section_id=%s""",(p["citation_id"],p["paper_id"],p["revision"],p["section_id"])).fetchone()
            if not ref or ref["reference_text"][:800]!=p["evidence_text"] or ref["target_paper_id"] not in (None,n["id"]):
                raise ValueError("Changed citation")
            ax,doi,target,_=resolver.resolve(ref["reference_text"])
            if target!=n["id"] or target==p["paper_id"] or p["edge_id"]!=uid("CITES",p["citation_id"],target):
                raise ValueError("Unverified citation")
            t=catalog[target]
            if not ax and not (doi and t.get("doi") and norm(t["doi"])==doi):
                words=norm(ref["reference_text"])
                if str(t["year"]) not in words or not any(norm(a).split()[-1] in words for a in t["authors"] if isinstance(a,str) and a.strip()):
                    raise ValueError("Insufficient metadata")
        else:
            ch=conn.execute("""SELECT c.content,s.section_type FROM chunks c JOIN sections s USING(section_id)
              WHERE c.chunk_id=%s AND s.section_id=%s AND s.paper_id=%s AND s.revision=%s""",
              (p["chunk_id"],p["section_id"],p["paper_id"],p["revision"])).fetchone()
            if (not ch or k not in graph.RANGES or entity(n["type"],n["label"])["id"]!=n["id"]
                or not graph.semantic_ok(k,None,n,p,ch) or graph._type_conflict(dict(dst=n,kind=k,props=p))):
                raise ValueError("Unverified relation")


def store_batch(tx,rows,run):
    for kind in {r["predicate"] for r in rows}:
        if kind not in graph.RELATIONS:
            raise ValueError("Unknown relation")
        batch=[r for r in rows if r["predicate"]==kind]
        for label in {r["target"]["type"] for r in batch}:
            if label not in graph.LABELS:
                raise ValueError("Unknown label")
            group=[r for r in batch if r["target"]["type"]==label]
            create=("MATCH (n:Research:Paper {id:row.target.id})" if label=="Paper" else
                    f"""MERGE (n:Research {{id:row.target.id}})
                    ON CREATE SET n:{label},n+=row.target,n.entity_id=row.target.id,
                    n.canonical_name=row.target.label,n.aliases_normalized=row.aliases,n.refinement=$run""")
            result=tx.run(f"""UNWIND $rows AS row MATCH (p:Research:Paper {{id:row.props.paper_id}})
                {create}
                WITH p,n,row WHERE n:{label}
                MERGE (p)-[r:{kind} {{edge_id:row.props.edge_id}}]->(n)
                ON CREATE SET r+=row.props,r.refinement=$run,r.extraction_version=$tag
                RETURN count(r) AS n""",rows=[dict(r,aliases=[norm(a) for a in r["target"].get("aliases",[])]) for r in group],
                run=run,tag=TAG)
            if result.single()["n"]!=len(group):
                raise ValueError("Graph changed")


def rollback():
    """Undo only this plan's additions. Never detach or delete an existing shared node."""
    _,revs,digest=snapshot()
    plan=json.loads(PLAN.read_text(encoding="utf8"))
    if digest!=plan["digest"]:
        raise ValueError("Wrong backup")
    run=TAG+"-"+digest[:16]
    ids=[r["props"]["edge_id"] for r in plan["rows"]]
    with db.connect() as conn, graph.session() as s:
        if not conn.execute("SELECT pg_try_advisory_lock(61905531) AS ok").fetchone()["ok"]:
            raise RuntimeError("Graph build active")
        if revs!={k:v["active_revision"] for k,v in current(conn).items()}:
            raise ValueError("Changed corpus")
        for r in plan["rows"]:
            if r["predicate"]=="CITES":
                conn.execute("""UPDATE citations SET resolution_status=%s,target_paper_id=NULL
                    WHERE citation_id=%s AND target_paper_id=%s AND revision=%s""",
                    (r["old_status"],r["props"]["citation_id"],r["target"]["id"],r["props"]["revision"]))
        s.run("""MATCH ()-[r]->() WHERE r.refinement=$run AND r.edge_id IN $ids DELETE r""",
              run=run,ids=ids).consume()
        s.run("""MATCH (n:Research) WHERE n.refinement=$run AND NOT (n)--() DELETE n""",run=run).consume()


def apply():
    before,revs,digest=snapshot()
    plan=json.loads(PLAN.read_text(encoding="utf8"))
    pre=json.loads((ROOT/"before-audit.json").read_text(encoding="utf8"))
    if (plan["digest"]!=digest or plan["before"]!=before or pre["stats"]!=before or pre["missing_cites"]
        or any(pre["semantic"].get(x,0) for x in ("MISSING_SOURCE","STALE_REVISION"))):
        raise RuntimeError("Backup or source checks failed")
    run=TAG+"-"+digest[:16]
    rows=plan["rows"]
    if len(rows)>max(10,sum(before["edges"].values())//20):
        raise RuntimeError("Unexpectedly large change. Inspect proposal scope before proceeding.")
    with db.connect() as conn,graph.session() as s:
        if not conn.execute("SELECT pg_try_advisory_lock(61905531) AS ok").fetchone()["ok"]:
            raise RuntimeError("Graph build active")
        catalog=current(conn)
        if revs!={k:v["active_revision"] for k,v in catalog.items()}:
            raise RuntimeError("Active corpus changed")
        validate_rows(conn,rows,catalog)
        prior={r["id"] for r in s.run("MATCH ()-[r]->() WHERE r.refinement=$run RETURN r.edge_id AS id",run=run)}
        if not prior.issubset({r["props"]["edge_id"] for r in rows}):
            raise RuntimeError("Plan no longer covers the applied edges")
        if sum(graph.stats()["edges"].values())!=sum(before["edges"].values())+len(prior):
            raise RuntimeError("Unexpected graph change")
        for start in range(0,len(rows),50):
            batch=rows[start:start+50]
            for r in batch:
                a=r["props"]
                if r["predicate"]=="CITES":
                    cur=conn.execute("""UPDATE citations SET resolution_status='RESOLVED',target_paper_id=%s
                        WHERE citation_id=%s AND (resolution_status=%s OR target_paper_id=%s)""",
                        (r["target"]["id"],a["citation_id"],r["old_status"],r["target"]["id"]))
                    if cur.rowcount!=1:
                        raise RuntimeError("Citation changed")
            pending=[r for r in batch if r["props"]["edge_id"] not in prior]
            if pending:
                s.execute_write(store_batch,pending,run)
            conn.commit()
    print("Already applied",len(prior),"planned",len(rows),"run",run)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group(required=True)
    for opt in ("dry-run","apply","audit","rollback"):
        group.add_argument("--"+opt,action="store_true")
    cli.add_argument("--recheck",action="store_true",help="Revalidate previous dry-run candidates")
    cli.add_argument("--workspace",type=Path,help="Separate audit, backup and proposal directory for a new run")
    args=cli.parse_args()
    if args.workspace:
        ROOT=args.workspace
        ROOT.mkdir(exist_ok=True,parents=True)
        PLAN=ROOT/PLAN.name
        BACKUP=ROOT/BACKUP.name
    if args.dry_run:
        if preview(args.recheck) and not args.recheck:
            audit("before")
    elif args.rollback:
        rollback()
    elif args.apply:
        apply()
    else:
        audit("after")
