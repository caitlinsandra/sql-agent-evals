import base64
import sqlite3
import time
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.getenv("DB_PATH", "beauty.db")
MAX_ROWS = 100
TIMEOUT_SECONDS = 10

_READ_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _connect_readonly(db_path: str):
    return sqlite3.connect(
        Path(db_path).resolve().as_uri() + "?mode=ro",
        uri=True
    )


def _authorizer(allow_table_info=False):
    def authorize(action, arg1, arg2, db_name, trigger_name):
        if action in _READ_ACTIONS:
            return sqlite3.SQLITE_OK
        if (
            allow_table_info
            and action == sqlite3.SQLITE_PRAGMA
            and arg1 is not None
            and arg1.lower() == "table_info"
        ):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    return authorize


def _skip_line_comment(sql, i):
    n = len(sql)
    while i < n and sql[i] != "\n":
        i += 1
    return i


def _skip_block_comment(sql, i):
    n = len(sql)
    i += 2
    while i < n - 1:
        if sql[i] == "*" and sql[i + 1] == "/":
            return i + 2
        i += 1
    return n


def _skip_quoted(sql, i, quote):
    n = len(sql)
    i += 1
    while i < n:
        if sql[i] == quote:
            if i + 1 < n and sql[i + 1] == quote:
                i += 2
                continue
            return i + 1
        i += 1
    return n


def _skip_bracket_ident(sql, i):
    n = len(sql)
    i += 1
    while i < n and sql[i] != "]":
        i += 1
    return i + 1 if i < n else n


def _next_token(sql, i):
    """Return (kind, value, next_index). kind is word, punct, or end."""
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            i = _skip_line_comment(sql, i)
            continue
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            i = _skip_block_comment(sql, i)
            continue
        if ch in ("'", '"', "`"):
            start = i
            i = _skip_quoted(sql, i, ch)
            return ("quoted", sql[start:i], i)
        if ch == "[":
            start = i
            i = _skip_bracket_ident(sql, i)
            return ("quoted", sql[start:i], i)
        if ch.isalpha() or ch == "_":
            start = i
            i += 1
            while i < n and (sql[i].isalnum() or sql[i] == "_"):
                i += 1
            return ("word", sql[start:i], i)
        return ("punct", ch, i + 1)
    return ("end", "", n)


def _split_statements(sql):
    """Split on semicolons that are not inside strings, identifiers, or comments."""
    statements = []
    buf = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            start = i
            i = _skip_line_comment(sql, i)
            buf.append(sql[start:i])
            continue
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            start = i
            i = _skip_block_comment(sql, i)
            buf.append(sql[start:i])
            continue
        if ch in ("'", '"', "`"):
            start = i
            i = _skip_quoted(sql, i, ch)
            buf.append(sql[start:i])
            continue
        if ch == "[":
            start = i
            i = _skip_bracket_ident(sql, i)
            buf.append(sql[start:i])
            continue
        if ch == ";":
            statements.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    statements.append("".join(buf))
    return statements


def _statement_has_sql(fragment: str) -> bool:
    kind, _, _ = _next_token(fragment, 0)
    return kind != "end"


def _single_statement(query: str):
    """Return (sql, error). sql has no trailing statement semicolon."""
    if not isinstance(query, str):
        return None, "Query must be a string."
    parts = _split_statements(query)
    nonempty = [p for p in parts if _statement_has_sql(p)]
    if not nonempty:
        return None, "Only SELECT queries are allowed."
    if len(nonempty) > 1:
        return None, "Only one statement is allowed."
    return nonempty[0].strip(), None


def _consume_balanced_parens(sql, i):
    kind, value, i = _next_token(sql, i)
    if kind != "punct" or value != "(":
        return None
    depth = 1
    while depth:
        kind, value, i = _next_token(sql, i)
        if kind == "end":
            return None
        if kind == "punct" and value == "(":
            depth += 1
        elif kind == "punct" and value == ")":
            depth -= 1
    return i


def _is_readonly_select(sql: str) -> bool:
    """True for a single SELECT, or WITH whose main statement is SELECT."""
    kind, value, i = _next_token(sql, 0)
    if kind != "word":
        return False
    keyword = value.lower()
    if keyword == "select":
        return True
    if keyword != "with":
        return False

    kind, value, i = _next_token(sql, i)
    if kind == "word" and value.lower() == "recursive":
        kind, value, i = _next_token(sql, i)

    while True:
        if kind not in ("word", "quoted"):
            return False
        kind, value, i = _next_token(sql, i)
        if kind == "punct" and value == "(":
            # Optional CTE column list; rewind by re-parsing from current token start is hard,
            # so consume the parenthesized list we already entered.
            depth = 1
            while depth:
                kind, value, i = _next_token(sql, i)
                if kind == "end":
                    return False
                if kind == "punct" and value == "(":
                    depth += 1
                elif kind == "punct" and value == ")":
                    depth -= 1
            kind, value, i = _next_token(sql, i)
        if kind != "word" or value.lower() != "as":
            return False
        kind, value, next_i = _next_token(sql, i)
        if kind == "word" and value.lower() == "materialized":
            i = next_i
        elif kind == "word" and value.lower() == "not":
            kind, value, next_i = _next_token(sql, next_i)
            if kind != "word" or value.lower() != "materialized":
                return False
            i = next_i
        i = _consume_balanced_parens(sql, i)
        if i is None:
            return False
        kind, value, i = _next_token(sql, i)
        if kind == "punct" and value == ",":
            kind, value, i = _next_token(sql, i)
            continue
        break

    return kind == "word" and value.lower() == "select"


def _timed_out(start: float) -> bool:
    return (time.monotonic() - start) > TIMEOUT_SECONDS


def _json_safe_value(value):
    """Convert SQLite values to JSON-serializable Python types.

    BLOB values (bytes or memoryview) are returned as base64-encoded ASCII
    strings. Other SQLite types used here (None, int, float, str) are unchanged.
    """
    if isinstance(value, memoryview):
        value = value.tobytes()
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    return value


def _json_safe_row(row):
    return tuple(_json_safe_value(value) for value in row)


def get_schema(db_path: str | None = None):
    """Return every table and its columns, types, and primary keys."""
    conn = None
    try:
        conn = _connect_readonly(db_path or DB_PATH)
        conn.set_authorizer(_authorizer(allow_table_info=True))
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )]
        lines = []
        for table in tables:
            cols = []
            pragma = f"PRAGMA table_info({_quote_ident(table)})"
            for row in cur.execute(pragma):
                name, col_type, pk = row[1], row[2] or "", row[5]
                piece = f"{name} {col_type}".strip()
                if pk:
                    piece += " PK"
                cols.append(piece)
            lines.append(f"{table}: {', '.join(cols)}")
        return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"
    finally:
        if conn is not None:
            conn.close()


def run_sql(query: str, db_path: str | None = None) -> dict:
    """Run one read-only SELECT query, with a row cap and a timeout.

    Returned rows remain tuples. BLOB values are base64-encoded ASCII strings
    so the result can be serialized with json.dumps.
    """
    sql, error = _single_statement(query)
    if error:
        return {"error": error}
    if not _is_readonly_select(sql):
        return {"error": "Only SELECT queries are allowed."}

    conn = None
    start = time.monotonic()
    try:
        conn = _connect_readonly(db_path or DB_PATH)
        conn.set_authorizer(_authorizer(allow_table_info=False))
        conn.set_progress_handler(
            lambda: 1 if _timed_out(start) else 0, 1000
        )
        cur = conn.execute(sql)
        rows = []
        while len(rows) < MAX_ROWS + 1:
            if _timed_out(start):
                return {"error": "Query timed out."}
            batch = cur.fetchmany(MAX_ROWS + 1 - len(rows))
            if not batch:
                break
            rows.extend(batch)
        if _timed_out(start):
            return {"error": "Query timed out."}
        if cur.description is None:
            return {"error": "Only SELECT queries are allowed."}
        truncated = len(rows) > MAX_ROWS
        rows = [_json_safe_row(row) for row in rows[:MAX_ROWS]]
        columns = [d[0] for d in cur.description]
        return {"columns": columns, "rows": rows, "truncated": truncated}
    except Exception as e:
        message = str(e)
        if _timed_out(start) or "interrupt" in message.lower():
            return {"error": "Query timed out."}
        return {"error": message}
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    print(get_schema())
    print(run_sql(
        "SELECT brand_name, COUNT(*) AS n FROM product_info "
        "GROUP BY brand_name ORDER BY n DESC LIMIT 5"
    ))
    print(run_sql("DROP TABLE reviews"))
