"""PostgreSQL connections and revision-scoped stage bookkeeping."""
import os
from pathlib import Path


def connect():
    import psycopg
    from psycopg.rows import dict_row
    url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_DSN")
    if not url:
        raise ValueError("Missing DATABASE_URL or POSTGRES_DSN")
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5)


def migrate():
    with connect() as conn:
        conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))


def job(conn, paper_id, revision, stage, status, error_summary=None):
    conn.execute("""
        INSERT INTO ingest_jobs(paper_id,revision,stage,status,attempts,error_summary,finished_at)
        VALUES (%s,%s,%s,%s,1,%s,CASE WHEN %s='RUNNING' THEN NULL ELSE clock_timestamp() END)
        ON CONFLICT(paper_id,revision,stage) DO UPDATE SET
        attempts=ingest_jobs.attempts+(excluded.status='RUNNING')::int,
        started_at=CASE WHEN excluded.status='RUNNING' THEN clock_timestamp() ELSE ingest_jobs.started_at END,
        status=excluded.status,error_summary=excluded.error_summary,finished_at=excluded.finished_at
    """, (paper_id, revision, stage, status, error_summary, status))
