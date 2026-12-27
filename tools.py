import sqlite3
import time
import os
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("DB_PATH", "beauty.db")
MAX_ROWS = 100
TIMEOUT_SECONDS = 10


def get_schema() -> str:
    """Return every table and its columns, for the agent to read."""
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    cur = conn.cursor()
    tables = [r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )]
    lines = []
    for t in tables:
        cols = [r[1] for r in cur.execute(f"PRAGMA table_info({t})")]
        lines.append(f"{t}: {', '.join(cols)}")
    conn.close()
    return "\n".join(lines)


def run_sql(query: str) -> dict:
    """Run one read-only SELECT query, with a row cap and a timeout."""
    q = query.strip().rstrip(";")
    first_word = q.split(None, 1)[0].lower() if q else ""
    if first_word not in ("select", "with"):
        return {"error": "Only SELECT queries are allowed."}
    if ";" in q:
        return {"error": "Only one statement is allowed."}

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    start = time.time()
    conn.set_progress_handler(
        lambda: 1 if time.time() - start > TIMEOUT_SECONDS else 0, 10000
    )
    try:
        cur = conn.execute(q)
        rows = cur.fetchmany(MAX_ROWS)
        columns = [d[0] for d in cur.description]
        return {"columns": columns, "rows": rows, "truncated": len(rows) == MAX_ROWS}
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()


if __name__ == "__main__":
    print(get_schema())
    print(run_sql(
        "SELECT brand_name, COUNT(*) AS n FROM product_info "
        "GROUP BY brand_name ORDER BY n DESC LIMIT 5"
    ))
    print(run_sql("DROP TABLE reviews"))