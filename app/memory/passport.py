import json, sqlite3, os
from contextlib import contextmanager
from datetime import datetime, timezone

@contextmanager
def db():
    con = sqlite3.connect(os.getenv("CINEVISA_PASSPORT_DB", "cinevisa_passport.sqlite3"))
    try:
        con.execute("CREATE TABLE IF NOT EXISTS discoveries (id INTEGER PRIMARY KEY, user_id TEXT, query TEXT, created TEXT, payload TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS watchlist (user_id TEXT, movie_id TEXT, status TEXT, payload TEXT, PRIMARY KEY(user_id,movie_id))")
        con.execute("CREATE TABLE IF NOT EXISTS title_feedback (user_id TEXT, session_id TEXT, movie_id TEXT, verdict TEXT, PRIMARY KEY(user_id,session_id,movie_id,verdict))")
        with con: yield con
    finally: con.close()

def record(user, query, recs):
    if recs:
        with db() as c: c.execute("INSERT INTO discoveries(user_id,query,created,payload) VALUES(?,?,?,?)", (user,query,datetime.now(timezone.utc).isoformat(),json.dumps(recs)))

def history(user):
    with db() as c: rows=c.execute("SELECT id,query,created,payload FROM discoveries WHERE user_id=? ORDER BY id DESC",(user,)).fetchall()
    return [dict(id=i,query=q,created=t,recommendations=json.loads(p)) for i,q,t,p in rows]

def watchlist(user):
    with db() as c: rows=c.execute("SELECT movie_id,status,payload FROM watchlist WHERE user_id=?",(user,)).fetchall()
    return [dict(movie_id=i,status=s,recommendation=json.loads(p)) for i,s,p in rows]

def save(user, movie_id, status):
    if status == "remove":
        with db() as c: c.execute("DELETE FROM watchlist WHERE user_id=? AND movie_id=?",(user,movie_id))
        return True
    rec=next((r for h in history(user) for r in h["recommendations"] if str(r["movie"]["id"])==movie_id),None)
    if not rec: return False
    with db() as c: c.execute("INSERT INTO watchlist VALUES(?,?,?,?) ON CONFLICT(user_id,movie_id) DO UPDATE SET status=excluded.status,payload=excluded.payload",(user,movie_id,status,json.dumps(rec)))
    return True

def clear(user):
    with db() as c:
        c.execute("DELETE FROM title_feedback WHERE user_id=?",(user,)); c.execute("DELETE FROM discoveries WHERE user_id=?",(user,)); c.execute("DELETE FROM watchlist WHERE user_id=?",(user,))


def record_feedback(user, session, movie_id, verdict):
    with db() as c:
        if verdict.startswith("Watched"):
            c.execute("DELETE FROM title_feedback WHERE user_id=? AND movie_id=? AND verdict IN (?,?)", (user,movie_id,"Watched · enjoyed","Watched · not for me"))
        c.execute("INSERT OR IGNORE INTO title_feedback VALUES (?,?,?,?)", (user,session,movie_id,verdict))

def excluded_ids(user, session):
    with db() as c:
        rows=c.execute("SELECT movie_id FROM title_feedback WHERE user_id=? AND (verdict IN ('Don''t recommend again','Watched · enjoyed','Watched · not for me') OR (session_id=? AND verdict='Not relevant'))",(user,session)).fetchall()
    return {r[0] for r in rows}
