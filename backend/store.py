import json
import os
from threading import Event

from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from ai.rag import embed, split

load_dotenv()
pool = ConnectionPool(
    kwargs=dict(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=int(os.getenv("PGPORT", "55432")),
        dbname=os.getenv("PGDATABASE", "scholar"),
        user=os.getenv("PGUSER", "scholar"),
        password=os.environ["POSTGRES_PASSWORD"],
        row_factory=dict_row,
    ),
    open=False,
    min_size=1,
    max_size=8,
    timeout=10,
)
stop = Event()


def index_one():
    with pool.connection() as db:
        doc = db.execute("""UPDATE documents SET status='indexing' WHERE id=(
  SELECT id FROM documents WHERE status='pending' ORDER BY created LIMIT 1 FOR UPDATE SKIP LOCKED)
  RETURNING id,name,workspace,content""").fetchone()
    if not doc:
        return False
    try:
        pages, chunks = split(doc["name"], doc["content"])
        records = []
        for offset in range(0, len(chunks), 16):
            batch = chunks[offset : offset + 16]
            vectors = embed([p for _, p in batch])
            records.extend(
                (doc["workspace"], doc["id"], offset + i, page, p, json.dumps(v))
                for i, ((page, p), v) in enumerate(zip(batch, vectors))
            )
        with pool.connection() as db:
            db.cursor().executemany(
                "INSERT INTO chunks(workspace,document,ordinal,page,passage,embedding) VALUES(%s,%s,%s,%s,%s,%s::vector)",
                records,
            )
            db.execute(
                "UPDATE documents SET status='ready',pages=%s WHERE id=%s",
                (pages, doc["id"]),
            )
    except Exception as exc:
        error = (
            str(exc)
            if type(exc) is ValueError
            else "Cannot process this file. Check its encoding and format."
        )
        with pool.connection() as db:
            db.execute(
                "UPDATE documents SET status='failed',error=%s WHERE id=%s",
                (error[:200], doc["id"]),
            )
    return True


def worker():
    while not stop.is_set():
        if not index_one():
            stop.wait(0.5)
