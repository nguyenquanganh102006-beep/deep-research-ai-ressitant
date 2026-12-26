"""Preview evaluation evidence from active chunks. --apply adds verified edges only."""
import argparse
from src.structured import db, graph
from src.structured.evaluation import explicit_evaluations
from src.structured.graph_extract import compact, edge, entity, norm, uid


def collect(conn, session):
    existing = set()
    for r in session.run("""MATCH (p:Paper)-[r:EVALUATED_ON]->(d:Dataset)
            RETURN p.id AS pid,r.revision AS rev,d.label AS name,r.edge_id AS eid"""):
        existing.add((r["pid"],r["rev"],entity("Dataset",r["name"])["label"]))
        existing.add(r["eid"])
    with conn.cursor(name="evaluation_scan") as cur:
        cur.execute("""SELECT p.paper_id,p.active_revision,c.chunk_id,c.section_id,c.page_start,
                       c.content,s.section_type FROM chunks c JOIN sections s USING(section_id)
                       JOIN papers p ON p.paper_id=s.paper_id AND p.active_revision=s.revision
                       WHERE p.status='READY' AND p.graph_status IN ('READY','PARTIAL')
                       AND s.section_type NOT IN ('RELATED_WORK','REFERENCES')
                       AND c.content ILIKE '%on%'
                       ORDER BY p.paper_id,s.section_order,c.chunk_order""")
        for row in cur:
            for quote,name,attrs in explicit_evaluations(row["section_type"],compact(row["content"])):
                target=entity("Dataset",name)
                key=(row["paper_id"],row["active_revision"],target["label"])
                item=edge(row,target,"EVALUATED_ON",quote,"rule_extraction",row)
                props=item["props"]
                props.update(evaluation_name=name,extraction_version="explicit-eval-1",**attrs)
                if attrs:
                    props["edge_id"]=uid(props["edge_id"],quote)
                if props["edge_id"] in existing or (not attrs and key in existing):
                    continue
                if not graph.semantic_ok("EVALUATED_ON",None,target,props,row):
                    raise ValueError("Evaluation failed source validation")
                target.update(entity_id=target["id"],canonical_name=target["label"],
                              aliases_normalized=[norm(a) for a in target["aliases"]])
                existing.update((key,props["edge_id"]))
                print(row["paper_id"],row["page_start"],name,attrs,quote[:320])
                yield item


def write(tx,rows):
    result=tx.run("""UNWIND $rows AS row
        MATCH (p:Research:Paper {id:row.props.paper_id})
        MERGE (n:Research {id:row.target.id})
        ON CREATE SET n:Dataset,n += row.target
        WITH p,n,row WHERE n:Dataset
        MERGE (p)-[r:EVALUATED_ON {edge_id:row.props.edge_id}]->(n)
        ON CREATE SET r += row.props
        RETURN count(r) AS total""",rows=rows)
    if result.single()["total"]!=len(rows):
        raise ValueError("Missing paper or dataset")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    with db.connect() as conn,graph.session() as session:
        rows=list(collect(conn,session))
        if args.apply and rows:
            active=graph._active(conn,{r["props"]["paper_id"] for r in rows})
            if any(active[r["props"]["paper_id"]]["active_revision"]!=r["props"]["revision"] for r in rows):
                raise ValueError("Revision changed")
            session.execute_write(write,rows)
        print("Applied" if args.apply else "Preview",len(rows))
