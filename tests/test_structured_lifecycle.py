"""Opt-in integration test. Uses a disposable schema and three unique Qdrant collections."""
import os
import sys
import unittest
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


@unittest.skipUnless(os.getenv("DR_TEST_LIFECYCLE") == "1", "Needs corpus PDF, E5, PG and Qdrant")
class Lifecycle(unittest.TestCase):
    def test_upload_replay_update_retire(self):
        from psycopg import sql
        from src.structured import db, ingest, vectors, search
        from src.structured.api import paper
        from fastapi import HTTPException
        prefix = "drtest_" + uuid.uuid4().hex
        schema = sql.Identifier(prefix)
        row = next(ingest.read_rows(ingest.MANIFEST))
        pdf = ingest.local_path(row["source_path"]).read_bytes()
        settings = {k.upper()+"_COLLECTION": prefix+"_"+k for k in vectors.LEVELS}
        with db.connect() as admin:
            admin.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
            admin.commit()
            try:
                with TemporaryDirectory(dir=ingest.ROOT) as folder, patch.object(ingest,"ROOT",Path(folder)), patch.dict(
                        os.environ, PGOPTIONS="-c search_path="+prefix, **settings):
                    with db.connect() as conn:
                        self.assertEqual(conn.execute("SELECT current_schema() AS s").fetchone()["s"],prefix)
                    db.migrate()
                    pid = ingest.upload(pdf, row["title"],paper_id="upload:"+prefix)
                    before = paper(pid)
                    self.assertTrue(before["sections"])
                    self.assertEqual(pid, ingest.upload(pdf,row["title"]))
                    self.assertEqual(before, paper(pid))
                    changed = row["title"]+" (updated metadata)"
                    with patch("src.structured.search.delete_revision",side_effect=ConnectionError):
                        self.assertEqual(pid, ingest.upload(pdf, changed, paper_id=pid))
                    with db.connect() as conn:
                        self.assertGreaterEqual(ingest.retry_cleanup(conn), 1)
                    current = paper(pid)
                    self.assertNotEqual(before["active_revision"], current["active_revision"])
                    hits = search.search("paper",changed,{"paper_ids":[pid]})["results"]
                    self.assertEqual([h["revision"] for h in hits],[current["active_revision"]])
                    with db.connect() as conn:
                        self.assertTrue(ingest.audit(conn))
                    # A missing PDF in the middle of a batch must not block the next paper.
                    import json
                    from types import SimpleNamespace
                    from contextlib import redirect_stdout
                    from io import StringIO
                    manifest = Path(folder)/"batch.jsonl"
                    missing = dict(row, paper_id="upload:missing", arxiv_id=None,
                                   source_path="data/no-such-file.pdf")
                    last = dict(row, paper_id="upload:last",arxiv_id=None)
                    # Exercise orchestration separately from the real upload vectors above.
                    with patch("src.structured.search.index_revision") as index, redirect_stdout(StringIO()):
                        manifest.write_text("\n".join(map(json.dumps, [missing,last])),encoding="utf8")
                        args = SimpleNamespace(manifest=manifest, resume=True, paper_id=None, limit=None,
                                               through="publish",ready_only=False,reactivate=False)
                        ingest.run(args)
                        self.assertEqual(index.call_count,1)
                        with db.connect() as conn:
                            states = {r["paper_id"]:r["status"] for r in conn.execute(
                                "SELECT paper_id,status FROM papers")}
                        self.assertEqual(states["upload:missing"],"FAILED")
                        self.assertEqual(states["upload:last"],"READY")
                        manifest.write_text(json.dumps(dict(row,paper_id="upload:missing",arxiv_id=None))+
                                            "\n"+json.dumps(last),encoding="utf8")
                        ingest.run(args)
                        self.assertEqual(index.call_count,2)
                        self.assertEqual(paper("upload:missing")["title"],row["title"])
                        with db.connect() as conn:
                            conn.execute("UPDATE papers SET status='INACTIVE' WHERE paper_id IN ('upload:missing','upload:last')")
                    with patch.object(sys,"argv",["ingest","inactivate","--paper-id",pid]):
                        ingest.main()
                    with self.assertRaises(HTTPException):
                        paper(pid)
                    self.assertFalse(search.search("paper",changed,{"paper_ids":[pid]})["results"])
                    with db.connect() as conn:
                        self.assertTrue(ingest.audit(conn))
            finally:
                admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
                for name in settings.values():
                    if vectors.client().collection_exists(name):
                        vectors.client().delete_collection(name)
                vectors._ensure.cache_clear()
