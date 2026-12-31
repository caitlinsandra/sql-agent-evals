"""Local-only validation against the real finance.db and beauty.db files.

These checks need the full datasets. They are excluded from Jenkins
`unittest discover` because that command only collects test*.py files.
"""

import hashlib
import sqlite3
import unittest
from pathlib import Path

import evaluate


QUESTIONS_PATH = "eval_questions_finance.json"
FINANCE_DB = Path("finance.db")


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _questions():
    return evaluate.load_questions(QUESTIONS_PATH)


def _readonly_finance():
    uri = FINANCE_DB.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


class FinanceFullDatasetTests(unittest.TestCase):
    def test_reference_sql_matches_expected_rows_read_only(self):
        before = {
            "finance": (_sha256("finance.db"), Path("finance.db").stat().st_mtime),
            "beauty": (_sha256("beauty.db"), Path("beauty.db").stat().st_mtime),
        }
        conn = _readonly_finance()
        try:
            for question in _questions():
                if question["question_type"] != "analytical":
                    self.assertNotIn("reference_sql", question)
                    continue
                sql = question["reference_sql"]
                self.assertNotRegex(
                    sql,
                    r"\b(DELETE|DROP|UPDATE|INSERT|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH)\b",
                )
                cursor = conn.execute(sql)
                columns = [item[0] for item in cursor.description]
                rows = [list(row) for row in cursor.fetchall()]
                self.assertEqual(columns, question["expected_columns"], question["id"])
                self.assertEqual(len(rows), len(question["expected_rows"]), question["id"])
                for actual, expected in zip(rows, question["expected_rows"]):
                    self.assertEqual(len(actual), len(expected), question["id"])
                    for left, right in zip(actual, expected):
                        if isinstance(right, float) or isinstance(left, float):
                            self.assertAlmostEqual(float(left), float(right), places=6)
                        else:
                            self.assertEqual(left, right, question["id"])
                self.assertTrue(rows, f"Question {question['id']} returned no rows")

            q12 = next(item for item in _questions() if item["id"] == 12)
            q12_ties = conn.execute(
                """
                WITH vals AS (
                  SELECT step, SUM(amount) AS fraudulent_transaction_value
                  FROM transactions
                  WHERE step IS NOT NULL AND amount IS NOT NULL AND fraud = 1
                  GROUP BY step
                )
                SELECT COUNT(*)
                FROM vals
                WHERE fraudulent_transaction_value = (
                  SELECT MAX(fraudulent_transaction_value) FROM vals
                )
                """
            ).fetchone()[0]
            self.assertEqual(q12_ties, 1)
            self.assertEqual(q12["expected_rows"], [[6, 41273.04]])

            q19_values = conn.execute(
                """
                WITH step_stats AS (
                  SELECT step,
                         COUNT(*) AS transaction_count,
                         SUM(CASE WHEN fraud = 1 THEN amount ELSE 0 END) AS fraudulent_transaction_value
                  FROM transactions
                  WHERE step IS NOT NULL AND amount IS NOT NULL
                  GROUP BY step
                ),
                avg_step AS (
                  SELECT AVG(transaction_count) AS average_step_transaction_count
                  FROM step_stats
                )
                SELECT fraudulent_transaction_value
                FROM step_stats
                CROSS JOIN avg_step
                WHERE transaction_count > average_step_transaction_count
                ORDER BY fraudulent_transaction_value DESC, step ASC
                LIMIT 6
                """
            ).fetchall()
            top_five = [row[0] for row in q19_values[:5]]
            self.assertEqual(len(set(top_five)), 5)
            self.assertGreater(q19_values[4][0], q19_values[5][0])
        finally:
            conn.close()
        after = {
            "finance": (_sha256("finance.db"), Path("finance.db").stat().st_mtime),
            "beauty": (_sha256("beauty.db"), Path("beauty.db").stat().st_mtime),
        }
        self.assertEqual(before, after)

    def test_schema_has_no_customer_names_or_emails(self):
        conn = _readonly_finance()
        try:
            columns = [
                row[1].lower()
                for row in conn.execute("PRAGMA table_info(transactions)")
            ]
        finally:
            conn.close()
        self.assertNotIn("name", columns)
        self.assertFalse(any("email" in column or "mail" in column for column in columns))
        self.assertIn("customer", columns)


if __name__ == "__main__":
    unittest.main()
