import os, psycopg
from pgvector.psycopg import register_vector
import numpy as np

dsn = os.environ.get(
    "BOOK_PG_DSN", "postgresql://postgres:ch11@localhost:5433/postgres")
with psycopg.connect(dsn, autocommit=True) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    for label, sql in [
            ("server ", "SHOW server_version"),
            ("vector ", "SELECT extversion FROM pg_extension "
                        "WHERE extname = 'vector'")]:
        val = conn.execute(sql).fetchone()[0]
        print(f"{label}: {val.decode() if isinstance(val, bytes) else val}")
    conn.execute("DROP TABLE IF EXISTS smoke")
    conn.execute("CREATE TABLE smoke (id int, v vector(3))")
    for i, v in enumerate([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0.9, 0.1, 0]]):
        conn.execute("INSERT INTO smoke VALUES (%s, %s)", (i, np.array(v)))
    for idx in ("ivfflat (v vector_cosine_ops) WITH (lists = 1)",
                "hnsw (v vector_cosine_ops)"):
        conn.execute("DROP INDEX IF EXISTS smoke_idx")
        conn.execute(f"CREATE INDEX smoke_idx ON smoke USING {idx}")
        rows = conn.execute(
            "SELECT id FROM smoke ORDER BY v <=> %s LIMIT 2",
            (np.array([1, 0, 0]),)).fetchall()
        print(f"{idx.split()[0]:8}: nearest to [1,0,0] -> "
              f"ids {[r[0] for r in rows]}")
    conn.execute("DROP TABLE smoke")
