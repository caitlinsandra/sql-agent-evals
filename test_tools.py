"""Unit tests for tools.py. Uses a temporary SQLite database only."""

import base64
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import tools


ROW_COUNT = 160


def _snapshot(db_path):
    conn = sqlite3.connect(db_path)
    try:
        schema = list(conn.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
        ))
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )]
        contents = {}
        for table in tables:
            contents[table] = list(conn.execute(f'SELECT * FROM "{table}" ORDER BY 1'))
        return schema, contents
    finally:
        conn.close()


class ToolsTestCase(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmpdir.name, "tools_test.db")
        self._orig_db_path = tools.DB_PATH
        self._orig_timeout = tools.TIMEOUT_SECONDS
        tools.DB_PATH = self.db_path
        tools.TIMEOUT_SECONDS = 10

        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                "CREATE TABLE products ("
                "product_id INTEGER PRIMARY KEY, "
                "name TEXT NOT NULL, "
                "price REAL, "
                "note TEXT"
                ")"
            )
            conn.execute(
                "CREATE TABLE reviews ("
                "review_id INTEGER PRIMARY KEY, "
                "product_id INTEGER, "
                "body TEXT"
                ")"
            )
            conn.executemany(
                "INSERT INTO products (product_id, name, price, note) VALUES (?, ?, ?, ?)",
                [
                    (i, f"product-{i}", float(i), "semi;colon" if i == 1 else f"note-{i}")
                    for i in range(1, ROW_COUNT + 1)
                ],
            )
            conn.executemany(
                "INSERT INTO reviews (review_id, product_id, body) VALUES (?, ?, ?)",
                [(i, 1, f"review;{i}") for i in range(1, 6)],
            )
            conn.commit()
        finally:
            conn.close()

        self.before = _snapshot(self.db_path)

    def tearDown(self):
        tools.DB_PATH = self._orig_db_path
        tools.TIMEOUT_SECONDS = self._orig_timeout
        self._tmpdir.cleanup()

    def assert_db_unchanged(self):
        self.assertEqual(_snapshot(self.db_path), self.before)

    def test_get_schema_returns_string_with_types_and_primary_keys(self):
        schema = tools.get_schema()
        self.assertIsInstance(schema, str)
        self.assertIn("products:", schema)
        self.assertIn("product_id INTEGER PK", schema)
        self.assertIn("name TEXT", schema)
        self.assertIn("price REAL", schema)
        self.assertIn("reviews:", schema)
        self.assertIn("review_id INTEGER PK", schema)
        self.assertIn("body TEXT", schema)

    def test_get_schema_connection_failure_returns_string(self):
        tools.DB_PATH = os.path.join(self._tmpdir.name, "missing.db")
        schema = tools.get_schema()
        self.assertIsInstance(schema, str)
        self.assertTrue(schema.startswith("Error:"))

    def test_select_returns_expected_shape_and_tuple_rows(self):
        result = tools.run_sql(
            "SELECT product_id, name FROM products WHERE product_id = 1"
        )
        self.assertEqual(set(result), {"columns", "rows", "truncated"})
        self.assertEqual(result["columns"], ["product_id", "name"])
        self.assertEqual(result["rows"], [(1, "product-1")])
        self.assertIsInstance(result["rows"][0], tuple)
        self.assertFalse(result["truncated"])

    def test_lowercase_keywords(self):
        result = tools.run_sql("select name from products where product_id = 2")
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [("product-2",)])

    def test_with_select_allowed(self):
        result = tools.run_sql(
            "WITH picked AS (SELECT name FROM products WHERE product_id = 3) "
            "SELECT name FROM picked"
        )
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [("product-3",)])

    def test_with_recursive_select_allowed(self):
        result = tools.run_sql(
            "WITH RECURSIVE cnt(x) AS ("
            "SELECT 1 UNION ALL SELECT x + 1 FROM cnt WHERE x < 3"
            ") SELECT x FROM cnt"
        )
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [(1,), (2,), (3,)])

    def test_trailing_semicolon_allowed(self):
        result = tools.run_sql("SELECT name FROM products WHERE product_id = 1;")
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [("product-1",)])

    def test_semicolon_inside_string_literal_allowed(self):
        result = tools.run_sql(
            "SELECT note FROM products WHERE note = 'semi;colon'"
        )
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [("semi;colon",)])

    def test_semicolon_inside_double_quoted_literal_allowed(self):
        result = tools.run_sql(
            'SELECT body FROM reviews WHERE body = "review;1"'
        )
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [("review;1",)])

    def test_sql_comments_allowed(self):
        queries = [
            "/* leading */ SELECT name FROM products WHERE product_id = 1",
            "-- leading\nSELECT name FROM products WHERE product_id = 1",
            "SELECT name FROM products WHERE product_id = 1 -- trailing comment",
            "SELECT name FROM products WHERE product_id = 1; /* trailing */",
        ]
        for query in queries:
            with self.subTest(query=query):
                result = tools.run_sql(query)
                self.assertNotIn("error", result, result)
                self.assertEqual(result["rows"], [("product-1",)])

    def test_multiple_statements_rejected(self):
        result = tools.run_sql("SELECT 1; SELECT 2")
        self.assertEqual(result, {"error": "Only one statement is allowed."})
        result = tools.run_sql("SELECT 1; DROP TABLE products")
        self.assertEqual(result, {"error": "Only one statement is allowed."})
        self.assert_db_unchanged()

    def test_destructive_sql_rejected_and_db_unchanged(self):
        statements = [
            "DELETE FROM products",
            "INSERT INTO products (product_id, name, price, note) VALUES (999, 'x', 1, 'n')",
            "UPDATE products SET name = 'x'",
            "DROP TABLE products",
            "ALTER TABLE products ADD COLUMN extra TEXT",
            "CREATE TABLE evil (id INTEGER)",
            "ATTACH DATABASE ':memory:' AS other",
            "DETACH DATABASE other",
            "PRAGMA writable_schema = ON",
        ]
        for query in statements:
            with self.subTest(query=query):
                result = tools.run_sql(query)
                self.assertIn("error", result)
                self.assert_db_unchanged()

    def test_destructive_with_statements_rejected_and_db_unchanged(self):
        statements = [
            "WITH x AS (SELECT 1) DELETE FROM products",
            "WITH x AS (SELECT 1 AS n) INSERT INTO products "
            "(product_id, name, price, note) SELECT 999, 'x', 1.0, 'n'",
            "WITH x AS (SELECT 1) UPDATE products SET name = 'x'",
            "with x as (select 1) delete from products",
        ]
        for query in statements:
            with self.subTest(query=query):
                result = tools.run_sql(query)
                self.assertEqual(result, {"error": "Only SELECT queries are allowed."})
                self.assert_db_unchanged()

    def test_row_limit_and_accurate_truncation(self):
        many = tools.run_sql("SELECT product_id FROM products ORDER BY product_id")
        self.assertNotIn("error", many)
        self.assertEqual(len(many["rows"]), 100)
        self.assertTrue(many["truncated"])
        self.assertLessEqual(len(many["rows"]), 100)

        exact = tools.run_sql(
            "SELECT product_id FROM products WHERE product_id <= 100 ORDER BY product_id"
        )
        self.assertEqual(len(exact["rows"]), 100)
        self.assertFalse(exact["truncated"])

        few = tools.run_sql(
            "SELECT product_id FROM products WHERE product_id <= 5 ORDER BY product_id"
        )
        self.assertEqual(len(few["rows"]), 5)
        self.assertFalse(few["truncated"])

    def test_invalid_sql_returns_error(self):
        result = tools.run_sql("SELECT FROM")
        self.assertIn("error", result)
        self.assertIsInstance(result["error"], str)

        result = tools.run_sql("SELECT missing_column FROM products")
        self.assertIn("error", result)

    def test_invalid_table_returns_error(self):
        result = tools.run_sql("SELECT * FROM missing_table")
        self.assertIn("error", result)
        self.assertIsInstance(result["error"], str)
        self.assert_db_unchanged()

    def test_empty_results(self):
        result = tools.run_sql(
            "SELECT product_id, name FROM products WHERE product_id = 0"
        )
        self.assertEqual(set(result), {"columns", "rows", "truncated"})
        self.assertEqual(result["columns"], ["product_id", "name"])
        self.assertEqual(result["rows"], [])
        self.assertFalse(result["truncated"])

    def test_authorizer_denies_writes_attach_detach_independently_of_parser(self):
        conn = tools._connect_readonly(tools.DB_PATH)
        try:
            conn.set_authorizer(tools._authorizer(allow_table_info=False))
            denied = [
                "DELETE FROM products",
                "INSERT INTO products (product_id, name, price, note) "
                "VALUES (999, 'x', 1.0, 'n')",
                "UPDATE products SET name = 'x'",
                "DROP TABLE products",
                "ALTER TABLE products ADD COLUMN extra TEXT",
                "ATTACH DATABASE ':memory:' AS other",
                "DETACH DATABASE other",
            ]
            for sql in denied:
                with self.subTest(sql=sql):
                    with self.assertRaises(sqlite3.DatabaseError) as ctx:
                        conn.execute(sql)
                    self.assertIn("not authorized", str(ctx.exception).lower())
        finally:
            conn.close()
        self.assert_db_unchanged()

    def test_connection_failure_returns_error(self):
        tools.DB_PATH = os.path.join(self._tmpdir.name, "missing.db")
        result = tools.run_sql("SELECT 1")
        self.assertIn("error", result)
        self.assertIsInstance(result["error"], str)

    def test_timeout_during_execution(self):
        tools.TIMEOUT_SECONDS = 0.2
        started = time.monotonic()
        result = tools.run_sql(
            "WITH RECURSIVE cnt(x) AS ("
            "SELECT 1 UNION ALL SELECT x + 1 FROM cnt"
            ") SELECT max(x) FROM cnt"
        )
        elapsed = time.monotonic() - started
        self.assertEqual(result, {"error": "Query timed out."})
        self.assertLess(elapsed, 5)

    def test_timeout_during_fetching(self):
        tools.TIMEOUT_SECONDS = 0.05
        real_connect = tools.sqlite3.connect

        class SlowFetchCursor:
            def __init__(self, cursor):
                self._cursor = cursor

            def fetchmany(self, size=None):
                time.sleep(0.2)
                if size is None:
                    return self._cursor.fetchmany()
                return self._cursor.fetchmany(size)

            @property
            def description(self):
                return self._cursor.description

        class SlowFetchConnection:
            def __init__(self, conn):
                self._conn = conn

            def set_authorizer(self, *args, **kwargs):
                return self._conn.set_authorizer(*args, **kwargs)

            def set_progress_handler(self, *args, **kwargs):
                return self._conn.set_progress_handler(*args, **kwargs)

            def execute(self, *args, **kwargs):
                return SlowFetchCursor(self._conn.execute(*args, **kwargs))

            def close(self):
                return self._conn.close()

        def tracking_connect(*args, **kwargs):
            return SlowFetchConnection(real_connect(*args, **kwargs))

        tools.sqlite3.connect = tracking_connect
        try:
            result = tools.run_sql(
                "SELECT product_id FROM products WHERE product_id = 1"
            )
        finally:
            tools.sqlite3.connect = real_connect

        self.assertEqual(result, {"error": "Query timed out."})

    def test_connections_are_closed(self):
        real_connect = tools.sqlite3.connect
        opened = []

        def tracking_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            opened.append(conn)
            return conn

        tools.sqlite3.connect = tracking_connect
        try:
            tools.get_schema()
            tools.run_sql("SELECT name FROM products WHERE product_id = 1")
            tools.run_sql("SELECT missing FROM products")
            tools.DB_PATH = os.path.join(self._tmpdir.name, "missing.db")
            tools.get_schema()
            tools.run_sql("SELECT 1")
        finally:
            tools.sqlite3.connect = real_connect

        self.assertGreaterEqual(len(opened), 3)
        for conn in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")

    def test_readonly_uri_handles_special_path_characters(self):
        special_name = "beauty db?copy#1.db"
        special_path = os.path.join(self._tmpdir.name, special_name)
        source = sqlite3.connect(self.db_path)
        dest = sqlite3.connect(special_path)
        try:
            source.backup(dest)
        finally:
            source.close()
            dest.close()

        tools.DB_PATH = special_path
        uri = Path(special_path).resolve().as_uri() + "?mode=ro"
        self.assertIn("%20", uri)
        self.assertIn("%3F", uri)
        self.assertIn("%23", uri)
        self.assertTrue(uri.endswith("?mode=ro"))

        schema = tools.get_schema()
        self.assertIsInstance(schema, str)
        self.assertIn("products:", schema)

        result = tools.run_sql("SELECT name FROM products WHERE product_id = 1")
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [("product-1",)])

        denied = tools.run_sql("DELETE FROM products")
        self.assertIn("error", denied)
        conn = sqlite3.connect(special_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, ROW_COUNT)

    def test_with_materialized_hints_allowed(self):
        queries = [
            "WITH picked AS MATERIALIZED ("
            "SELECT name FROM products WHERE product_id = 4"
            ") SELECT name FROM picked",
            "WITH picked AS NOT MATERIALIZED ("
            "SELECT name FROM products WHERE product_id = 4"
            ") SELECT name FROM picked",
            "with picked as materialized ("
            "select name from products where product_id = 4"
            ") select name from picked",
            "with picked as not materialized ("
            "select name from products where product_id = 4"
            ") select name from picked",
        ]
        for query in queries:
            with self.subTest(query=query):
                result = tools.run_sql(query)
                self.assertNotIn("error", result, result)
                self.assertEqual(result["rows"], [("product-4",)])

    def test_blob_values_are_json_serializable_base64(self):
        blob = b"\x00\xffhello"
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                "CREATE TABLE blobs (blob_id INTEGER PRIMARY KEY, data BLOB)"
            )
            conn.execute("INSERT INTO blobs (blob_id, data) VALUES (1, ?)", (blob,))
            conn.commit()
        finally:
            conn.close()

        result = tools.run_sql("SELECT data FROM blobs WHERE blob_id = 1")
        self.assertNotIn("error", result)
        encoded = base64.b64encode(blob).decode("ascii")
        self.assertEqual(result["rows"], [(encoded,)])
        self.assertIsInstance(result["rows"][0][0], str)
        json.dumps(result)

    def test_run_sql_does_not_raise_on_failures(self):
        for query in ("SELECT FROM", "NOT SQL", "", "DELETE FROM products"):
            try:
                result = tools.run_sql(query)
            except Exception as exc:
                self.fail(f"run_sql raised {type(exc).__name__}: {exc}")
            self.assertIn("error", result)


if __name__ == "__main__":
    unittest.main()
