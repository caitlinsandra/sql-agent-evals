"""Multi-database tests. Uses temporary SQLite databases only; never beauty.db or finance.db."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import agent
import config
import tools
from tools import get_schema, run_sql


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


class FakeUsage:
    def __init__(self, input_tokens=11, output_tokens=7, total_tokens=18):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.total_tokens = total_tokens


def text_response(text, response_id="resp_text"):
    return SimpleNamespace(
        id=response_id,
        output=[SimpleNamespace(type="message")],
        output_text=text,
        usage=FakeUsage(),
    )


def tool_response(calls, response_id="resp_tool"):
    output = []
    for index, call in enumerate(calls):
        output.append(
            SimpleNamespace(
                type="function_call",
                name=call["name"],
                arguments=json.dumps(call.get("arguments", {})),
                call_id=call.get("call_id", f"call_{index}"),
            )
        )
    return SimpleNamespace(
        id=response_id,
        output=output,
        output_text="",
        usage=FakeUsage(),
    )


class MultiDatabaseFixture(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.beauty_path = str(Path(self.temp_dir.name) / "beauty.db")
        self.finance_path = str(Path(self.temp_dir.name) / "finance.db")
        self.decoy_path = str(Path(self.temp_dir.name) / "decoy.db")

        conn = sqlite3.connect(self.beauty_path)
        conn.execute("""
            CREATE TABLE products (
                id INTEGER PRIMARY KEY,
                name TEXT
            )
        """)
        conn.executemany(
            "INSERT INTO products VALUES (?, ?)",
            [(1, "Lipstick"), (2, "Cleanser")]
        )
        conn.commit()
        conn.close()

        conn = sqlite3.connect(self.finance_path)
        conn.execute("""
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY,
                amount REAL
            )
        """)
        conn.executemany(
            "INSERT INTO transactions VALUES (?, ?)",
            [(1, 100), (2, 200), (3, 300)]
        )
        conn.commit()
        conn.close()

        conn = sqlite3.connect(self.decoy_path)
        conn.execute("""
            CREATE TABLE decoy_items (
                id INTEGER PRIMARY KEY,
                label TEXT
            )
        """)
        conn.execute("INSERT INTO decoy_items VALUES (1, 'decoy')")
        conn.commit()
        conn.close()

        self._orig_db_path = tools.DB_PATH
        self._orig_beauty_path = config.DATABASES["beauty"]["path"]
        self._orig_finance_path = config.DATABASES["finance"]["path"]
        tools.DB_PATH = self.decoy_path
        config.DATABASES["beauty"]["path"] = self.beauty_path
        config.DATABASES["finance"]["path"] = self.finance_path

        self.beauty_before = _snapshot(self.beauty_path)
        self.finance_before = _snapshot(self.finance_path)
        self.decoy_before = _snapshot(self.decoy_path)

    def tearDown(self):
        tools.DB_PATH = self._orig_db_path
        config.DATABASES["beauty"]["path"] = self._orig_beauty_path
        config.DATABASES["finance"]["path"] = self._orig_finance_path
        self.temp_dir.cleanup()

    def assert_databases_unchanged(self):
        self.assertEqual(_snapshot(self.beauty_path), self.beauty_before)
        self.assertEqual(_snapshot(self.finance_path), self.finance_before)
        self.assertEqual(_snapshot(self.decoy_path), self.decoy_before)


class MultiDatabaseTests(MultiDatabaseFixture):
    def test_beauty_schema_isolation(self):
        schema = get_schema(self.beauty_path)

        self.assertIn("products", schema)
        self.assertNotIn("transactions", schema)

    def test_finance_schema_isolation(self):
        schema = get_schema(self.finance_path)

        self.assertIn("transactions", schema)
        self.assertNotIn("products", schema)

    def test_sql_execution_against_beauty_database(self):
        result = run_sql(
            "SELECT id, name FROM products ORDER BY id",
            self.beauty_path,
        )

        self.assertNotIn("error", result)
        self.assertEqual(result["columns"], ["id", "name"])
        self.assertEqual(result["rows"], [(1, "Lipstick"), (2, "Cleanser")])
        self.assertFalse(result["truncated"])
        self.assert_databases_unchanged()

    def test_sql_execution_against_finance_database(self):
        result = run_sql(
            "SELECT id, amount FROM transactions ORDER BY id",
            self.finance_path,
        )

        self.assertNotIn("error", result)
        self.assertEqual(result["columns"], ["id", "amount"])
        self.assertEqual(result["rows"], [(1, 100.0), (2, 200.0), (3, 300.0)])
        self.assertFalse(result["truncated"])
        self.assert_databases_unchanged()

    def test_beauty_query_rejects_finance_table(self):
        result = run_sql("SELECT id, amount FROM transactions", self.beauty_path)

        self.assertIn("error", result)
        self.assertNotIn("rows", result)
        self.assert_databases_unchanged()

    def test_finance_query_rejects_beauty_table(self):
        result = run_sql("SELECT id, name FROM products", self.finance_path)

        self.assertIn("error", result)
        self.assertNotIn("rows", result)
        self.assert_databases_unchanged()

    def test_explicit_beauty_path_overrides_default_for_schema_and_sql(self):
        self.assertEqual(tools.DB_PATH, self.decoy_path)

        schema = get_schema(self.beauty_path)
        self.assertIn("products", schema)
        self.assertNotIn("decoy_items", schema)
        self.assertNotIn("transactions", schema)

        result = run_sql("SELECT name FROM products ORDER BY id", self.beauty_path)
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [("Lipstick",), ("Cleanser",)])

        default_schema = get_schema()
        self.assertIn("decoy_items", default_schema)
        self.assertNotIn("products", default_schema)

        default_result = run_sql("SELECT name FROM products ORDER BY id")
        self.assertIn("error", default_result)
        self.assert_databases_unchanged()

    def test_explicit_finance_path_overrides_default_for_schema_and_sql(self):
        self.assertEqual(tools.DB_PATH, self.decoy_path)

        schema = get_schema(self.finance_path)
        self.assertIn("transactions", schema)
        self.assertNotIn("decoy_items", schema)
        self.assertNotIn("products", schema)

        result = run_sql(
            "SELECT amount FROM transactions ORDER BY id",
            self.finance_path,
        )
        self.assertNotIn("error", result)
        self.assertEqual(result["rows"], [(100.0,), (200.0,), (300.0,)])

        default_schema = get_schema()
        self.assertIn("decoy_items", default_schema)
        self.assertNotIn("transactions", default_schema)

        default_result = run_sql("SELECT amount FROM transactions ORDER BY id")
        self.assertIn("error", default_result)
        self.assert_databases_unchanged()

    def test_readonly_enforcement_on_beauty_database(self):
        statements = [
            "DELETE FROM products",
            "INSERT INTO products VALUES (3, 'Serum')",
            "UPDATE products SET name = 'Changed'",
            "DROP TABLE products",
            "ALTER TABLE products ADD COLUMN extra TEXT",
            "CREATE TABLE evil (id INTEGER)",
        ]
        for query in statements:
            with self.subTest(query=query):
                result = run_sql(query, self.beauty_path)
                self.assertIn("error", result)
                self.assert_databases_unchanged()

    def test_readonly_enforcement_on_finance_database(self):
        statements = [
            "DELETE FROM transactions",
            "INSERT INTO transactions VALUES (4, 400)",
            "UPDATE transactions SET amount = 0",
            "DROP TABLE transactions",
            "ALTER TABLE transactions ADD COLUMN extra TEXT",
            "CREATE TABLE evil (id INTEGER)",
        ]
        for query in statements:
            with self.subTest(query=query):
                result = run_sql(query, self.finance_path)
                self.assertIn("error", result)
                self.assert_databases_unchanged()

    def test_attach_of_other_database_is_rejected_from_beauty(self):
        attach_sql = f"ATTACH DATABASE '{self.finance_path}' AS other"
        result = run_sql(attach_sql, self.beauty_path)
        self.assertIn("error", result)

        joined = run_sql(
            f"{attach_sql}; SELECT amount FROM other.transactions",
            self.beauty_path,
        )
        self.assertEqual(joined, {"error": "Only one statement is allowed."})

        cross = run_sql("SELECT amount FROM other.transactions", self.beauty_path)
        self.assertIn("error", cross)
        self.assertNotIn("rows", cross)
        self.assert_databases_unchanged()

    def test_attach_of_other_database_is_rejected_from_finance(self):
        attach_sql = f"ATTACH DATABASE '{self.beauty_path}' AS other"
        result = run_sql(attach_sql, self.finance_path)
        self.assertIn("error", result)

        joined = run_sql(
            f"{attach_sql}; SELECT name FROM other.products",
            self.finance_path,
        )
        self.assertEqual(joined, {"error": "Only one statement is allowed."})

        cross = run_sql("SELECT name FROM other.products", self.finance_path)
        self.assertIn("error", cross)
        self.assertNotIn("rows", cross)
        self.assert_databases_unchanged()

    def test_authorizer_denies_attach_of_the_other_database(self):
        conn = tools._connect_readonly(self.beauty_path)
        try:
            conn.set_authorizer(tools._authorizer(allow_table_info=False))
            with self.assertRaises(sqlite3.DatabaseError) as ctx:
                conn.execute(f"ATTACH DATABASE '{self.finance_path}' AS other")
            self.assertIn("not authorized", str(ctx.exception).lower())
        finally:
            conn.close()

        conn = tools._connect_readonly(self.finance_path)
        try:
            conn.set_authorizer(tools._authorizer(allow_table_info=False))
            with self.assertRaises(sqlite3.DatabaseError) as ctx:
                conn.execute(f"ATTACH DATABASE '{self.beauty_path}' AS other")
            self.assertIn("not authorized", str(ctx.exception).lower())
        finally:
            conn.close()

        self.assert_databases_unchanged()


class MultiDatabaseAgentTests(MultiDatabaseFixture):
    def test_run_agent_passes_beauty_path_to_schema_and_sql(self):
        responses = [
            tool_response(
                [{"name": "get_schema", "arguments": {}}],
                response_id="resp_beauty_schema",
            ),
            tool_response(
                [{
                    "name": "run_sql",
                    "arguments": {"query": "SELECT name FROM products ORDER BY id"},
                }],
                response_id="resp_beauty_sql",
            ),
            text_response("Lipstick and Cleanser.", response_id="resp_beauty_done"),
        ]

        with patch.object(agent.client.responses, "create", side_effect=responses):
            with patch.object(agent, "get_schema", return_value="products: id INTEGER PK, name TEXT") as mocked_schema:
                with patch.object(
                    agent,
                    "run_sql",
                    return_value={"columns": ["name"], "rows": [("Lipstick",), ("Cleanser",)], "truncated": False},
                ) as mocked_sql:
                    result = agent.run_agent(
                        "List product names",
                        database_name="beauty",
                    )

        mocked_schema.assert_called_once_with(self.beauty_path)
        mocked_sql.assert_called_once_with(
            "SELECT name FROM products ORDER BY id",
            self.beauty_path,
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["sql_queries"], ["SELECT name FROM products ORDER BY id"])

    def test_run_agent_passes_finance_path_to_schema_and_sql(self):
        responses = [
            tool_response(
                [{"name": "get_schema", "arguments": {}}],
                response_id="resp_finance_schema",
            ),
            tool_response(
                [{
                    "name": "run_sql",
                    "arguments": {"query": "SELECT amount FROM transactions ORDER BY id"},
                }],
                response_id="resp_finance_sql",
            ),
            text_response("100, 200, and 300.", response_id="resp_finance_done"),
        ]

        with patch.object(agent.client.responses, "create", side_effect=responses):
            with patch.object(
                agent,
                "get_schema",
                return_value="transactions: id INTEGER PK, amount REAL",
            ) as mocked_schema:
                with patch.object(
                    agent,
                    "run_sql",
                    return_value={
                        "columns": ["amount"],
                        "rows": [(100.0,), (200.0,), (300.0,)],
                        "truncated": False,
                    },
                ) as mocked_sql:
                    result = agent.run_agent(
                        "List transaction amounts",
                        database_name="finance",
                    )

        mocked_schema.assert_called_once_with(self.finance_path)
        mocked_sql.assert_called_once_with(
            "SELECT amount FROM transactions ORDER BY id",
            self.finance_path,
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(
            result["sql_queries"],
            ["SELECT amount FROM transactions ORDER BY id"],
        )

    def test_beauty_run_sends_only_beauty_context_to_the_model(self):
        responses = [text_response("Beauty context received.")]

        with patch.object(agent.client.responses, "create", side_effect=responses) as mocked:
            result = agent.run_agent("What is in this database?", database_name="beauty")

        self.assertEqual(mocked.call_count, 1)
        instructions = mocked.call_args.kwargs["instructions"]
        self.assertIn(config.DATABASES["beauty"]["context"].strip(), instructions)
        self.assertIn("Sephora", instructions)
        self.assertIn("product_info", instructions)
        self.assertNotIn("BankSim", instructions)
        self.assertNotIn(config.DATABASES["finance"]["context"].strip(), instructions)
        self.assertEqual(result["status"], "completed")

    def test_finance_run_sends_only_finance_context_to_the_model(self):
        responses = [text_response("Finance context received.")]

        with patch.object(agent.client.responses, "create", side_effect=responses) as mocked:
            result = agent.run_agent("What is in this database?", database_name="finance")

        self.assertEqual(mocked.call_count, 1)
        instructions = mocked.call_args.kwargs["instructions"]
        self.assertIn(config.DATABASES["finance"]["context"].strip(), instructions)
        self.assertIn("BankSim", instructions)
        self.assertIn("transactions", instructions)
        self.assertNotIn("Sephora", instructions)
        self.assertNotIn(config.DATABASES["beauty"]["context"].strip(), instructions)
        self.assertEqual(result["status"], "completed")

    def test_invalid_database_is_rejected_before_api_calls(self):
        with patch.object(agent.client.responses, "create") as mocked:
            with self.assertRaises(ValueError) as ctx:
                agent.run_agent("How many rows are there?", database_name="invalid")

        self.assertIn("Unknown database", str(ctx.exception))
        mocked.assert_not_called()

    def test_sequential_runs_do_not_leak_database_selection(self):
        finance_responses = [
            tool_response(
                [{"name": "get_schema", "arguments": {}}],
                response_id="resp_seq_finance_schema",
            ),
            tool_response(
                [{
                    "name": "run_sql",
                    "arguments": {"query": "SELECT amount FROM transactions ORDER BY id"},
                }],
                response_id="resp_seq_finance_sql",
            ),
            text_response("Finance amounts listed.", response_id="resp_seq_finance_done"),
        ]
        beauty_responses = [
            tool_response(
                [{"name": "get_schema", "arguments": {}}],
                response_id="resp_seq_beauty_schema",
            ),
            tool_response(
                [{
                    "name": "run_sql",
                    "arguments": {"query": "SELECT name FROM products ORDER BY id"},
                }],
                response_id="resp_seq_beauty_sql",
            ),
            text_response("Beauty products listed.", response_id="resp_seq_beauty_done"),
        ]

        with patch.object(
            agent.client.responses,
            "create",
            side_effect=finance_responses + beauty_responses,
        ) as mocked:
            with patch.object(agent, "get_schema", return_value="schema") as mocked_schema:
                with patch.object(
                    agent,
                    "run_sql",
                    return_value={"columns": ["n"], "rows": [(1,)], "truncated": False},
                ) as mocked_sql:
                    finance_result = agent.run_agent(
                        "List amounts",
                        database_name="finance",
                    )
                    beauty_result = agent.run_agent(
                        "List products",
                        database_name="beauty",
                    )

        finance_instructions = mocked.call_args_list[0].kwargs["instructions"]
        beauty_instructions = mocked.call_args_list[3].kwargs["instructions"]

        self.assertIn("BankSim", finance_instructions)
        self.assertNotIn("Sephora", finance_instructions)
        self.assertIn("Sephora", beauty_instructions)
        self.assertNotIn("BankSim", beauty_instructions)

        self.assertEqual(
            [call.args[0] for call in mocked_schema.call_args_list],
            [self.finance_path, self.beauty_path],
        )
        self.assertEqual(
            [call.args for call in mocked_sql.call_args_list],
            [
                ("SELECT amount FROM transactions ORDER BY id", self.finance_path),
                ("SELECT name FROM products ORDER BY id", self.beauty_path),
            ],
        )
        self.assertEqual(finance_result["final_answer"], "Finance amounts listed.")
        self.assertEqual(beauty_result["final_answer"], "Beauty products listed.")

    def test_model_tool_arguments_cannot_override_selected_database_path(self):
        responses = [
            tool_response(
                [{
                    "name": "get_schema",
                    "arguments": {
                        "db_path": self.finance_path,
                        "database_name": "finance",
                    },
                }],
                response_id="resp_override_schema",
            ),
            tool_response(
                [{
                    "name": "run_sql",
                    "arguments": {
                        "query": "SELECT name FROM products ORDER BY id",
                        "db_path": self.finance_path,
                        "database_name": "finance",
                    },
                }],
                response_id="resp_override_sql",
            ),
            text_response("Used the application-selected database.", response_id="resp_override_done"),
        ]

        with patch.object(agent.client.responses, "create", side_effect=responses):
            with patch.object(agent, "get_schema", return_value="products: id INTEGER PK") as mocked_schema:
                with patch.object(
                    agent,
                    "run_sql",
                    return_value={"columns": ["name"], "rows": [("Lipstick",)], "truncated": False},
                ) as mocked_sql:
                    result = agent.run_agent(
                        "List products",
                        database_name="beauty",
                    )

        mocked_schema.assert_called_once_with(self.beauty_path)
        mocked_sql.assert_called_once_with(
            "SELECT name FROM products ORDER BY id",
            self.beauty_path,
        )
        self.assertNotEqual(mocked_schema.call_args.args[0], self.finance_path)
        self.assertNotEqual(mocked_sql.call_args.args[1], self.finance_path)
        self.assertEqual(result["status"], "completed")

    def test_agent_executes_sql_against_the_selected_temporary_database(self):
        responses = [
            tool_response(
                [{"name": "get_schema", "arguments": {}}],
                response_id="resp_live_schema",
            ),
            tool_response(
                [{
                    "name": "run_sql",
                    "arguments": {"query": "SELECT amount FROM transactions ORDER BY id"},
                }],
                response_id="resp_live_sql",
            ),
            text_response("The amounts are 100, 200, and 300.", response_id="resp_live_done"),
        ]

        with patch.object(agent.client.responses, "create", side_effect=responses):
            result = agent.run_agent(
                "List transaction amounts",
                database_name="finance",
            )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(
            result["sql_results"][0]["rows"],
            [(100.0,), (200.0,), (300.0,)],
        )
        self.assert_databases_unchanged()


if __name__ == "__main__":
    unittest.main()
