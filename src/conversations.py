"""Local conversation storage. A thread belongs to exactly one document scope."""
import json
import sqlite3
from contextlib import closing, contextmanager

from config import DATA_ROOT


@contextmanager
def database():
    folder = DATA_ROOT / "conversations"
    folder.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(folder / "history.sqlite")) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS turns (
            id INTEGER PRIMARY KEY, scope TEXT NOT NULL, thread TEXT NOT NULL,
            prompt TEXT NOT NULL, engine TEXT NOT NULL, answer TEXT,
            created TEXT DEFAULT (datetime('now','localtime')))""")
        db.execute("CREATE INDEX IF NOT EXISTS by_scope ON turns(scope, thread, id)")
        db.execute("CREATE TABLE IF NOT EXISTS deleted_turn_limit (singleton INTEGER PRIMARY KEY, last_id INTEGER NOT NULL)")
        yield db


def threads(scope):
    with database() as db:
        return db.execute("""SELECT t.thread, substr(t.prompt,1,60), t.created, g.n
            FROM turns t JOIN (SELECT min(id) first, max(id) last, count(*) n
            FROM turns WHERE scope=? GROUP BY thread) g ON t.id=g.first
            ORDER BY g.last DESC""", (scope,)).fetchall()


def history(scope, thread):
    with database() as db:
        rows = db.execute("""SELECT prompt, engine, answer FROM turns
            WHERE scope=? AND thread=? ORDER BY id""", (scope, thread))
        return [(q, engine, json.loads(a) if a else None) for q, engine, a in rows]


def begin(scope, thread, prompt, engine):
    with database() as db:
        # SQLite can reuse the largest deleted rowid. A late reply must never
        # overwrite a newer turn, including on databases created before deletion.
        return db.execute("""INSERT INTO turns(id,scope,thread,prompt,engine)
            SELECT max(coalesce((SELECT max(id) FROM turns), 0),
                       coalesce((SELECT last_id FROM deleted_turn_limit WHERE singleton=1), 0)) + 1,
                   ?,?,?,?""", (scope, thread, prompt, engine)).lastrowid


def delete_thread(scope, thread):
    """Remove only this conversation, keeping the ID high-water mark atomically."""
    with database() as db:
        db.execute("""INSERT INTO deleted_turn_limit VALUES(1, (SELECT coalesce(max(id),0) FROM turns))
                      ON CONFLICT(singleton) DO UPDATE SET last_id=max(last_id, excluded.last_id)""")
        return db.execute("DELETE FROM turns WHERE scope=? AND thread=?", (scope, thread)).rowcount


def finish(turn, answer):
    with database() as db:
        db.execute("UPDATE turns SET answer=? WHERE id=?",
                   (json.dumps(answer, ensure_ascii=False, default=str), turn))


def recent(query=""):
    """List thread titles across scopes, newest activity first, without loading answers."""
    with database() as db:
        needle = query.casefold()
        db.create_function("matches_prompt", 1, lambda text: needle in text.casefold())
        return db.execute("""SELECT t.scope, t.thread, t.prompt, latest.created
            FROM (SELECT min(id) first, max(id) last FROM turns GROUP BY scope, thread
                  HAVING ? = '' OR max(matches_prompt(prompt))) g
            JOIN turns t ON t.id=g.first JOIN turns latest ON latest.id=g.last
            ORDER BY g.last DESC""", (needle,)).fetchall()


def waiting_turns(scope, thread):
    """Identify recently submitted turns, including work started in another tab."""
    with database() as db:
        return tuple(row[0] for row in db.execute(
            """SELECT id FROM turns WHERE scope=? AND thread=? AND answer IS NULL
               AND created >= datetime('now','localtime','-5 minutes') ORDER BY id""",
            (scope, thread),
        ))
