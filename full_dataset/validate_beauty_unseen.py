"""Local-only validation against the real beauty.db and finance.db files.

These checks need the full datasets. They are excluded from Jenkins
`unittest discover` because that command only collects test*.py files.
"""

import hashlib
import sqlite3
import unittest
from pathlib import Path

import evaluate


QUESTIONS_PATH = "eval_questions_beauty_unseen.json"
BEAUTY_DB = Path("beauty.db")


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _questions():
    return evaluate.load_questions(QUESTIONS_PATH)


def _question(question_id):
    return next(item for item in _questions() if item["id"] == question_id)


def _readonly_beauty():
    uri = BEAUTY_DB.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


class BeautyUnseenFullDatasetTests(unittest.TestCase):
    def test_reference_sql_matches_expected_rows_read_only(self):
        before = {
            "finance": (_sha256("finance.db"), Path("finance.db").stat().st_mtime),
            "beauty": (_sha256("beauty.db"), Path("beauty.db").stat().st_mtime),
        }
        conn = _readonly_beauty()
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

            b08_ties = conn.execute(
                """
                WITH counts AS (
                  SELECT product_id, COUNT(*) AS review_count
                  FROM reviews
                  GROUP BY product_id
                )
                SELECT COUNT(*)
                FROM counts
                WHERE review_count = (
                  SELECT review_count
                  FROM counts
                  ORDER BY review_count DESC, product_id ASC
                  LIMIT 1 OFFSET 4
                )
                """
            ).fetchone()[0]
            self.assertEqual(b08_ties, 1)

            null_pos = conn.execute(
                "SELECT COUNT(*) FROM reviews WHERE total_pos_feedback_count IS NULL"
            ).fetchone()[0]
            self.assertEqual(null_pos, 0)
            equivalent = conn.execute(
                """
                SELECT
                  (SELECT COUNT(*) FROM (
                     SELECT product_id FROM reviews GROUP BY product_id HAVING COUNT(*) >= 100
                  )),
                  (SELECT COUNT(*) FROM (
                     SELECT product_id FROM reviews
                     WHERE total_pos_feedback_count IS NOT NULL
                     GROUP BY product_id HAVING COUNT(*) >= 100
                  ))
                """
            ).fetchone()
            self.assertEqual(equivalent[0], equivalent[1])

            b12 = _question("B12")
            self.assertIn("non-null positive feedback counts", b12["question"])
            self.assertIn("unrounded average", b12["question"])
            self.assertIn("smaller product_id", b12["question"])
            self.assertIn("total_pos_feedback_count IS NOT NULL", b12["reference_sql"])
            self.assertIn(
                "ORDER BY AVG(r.total_pos_feedback_count) DESC, p.product_id ASC",
                b12["reference_sql"],
            )
            self.assertNotIn(
                "ORDER BY ROUND(AVG(r.total_pos_feedback_count), 2)",
                b12["reference_sql"],
            )

            b12_ranked = conn.execute(
                """
                SELECT product_id,
                       AVG(total_pos_feedback_count) AS unrounded_average,
                       ROUND(AVG(total_pos_feedback_count), 2) AS rounded_average
                FROM reviews
                WHERE total_pos_feedback_count IS NOT NULL
                GROUP BY product_id
                HAVING COUNT(*) >= 100
                ORDER BY AVG(total_pos_feedback_count) DESC, product_id ASC
                LIMIT 6
                """
            ).fetchall()
            self.assertEqual(len(b12_ranked), 6)
            self.assertEqual(b12_ranked[3][0], "P385320")
            self.assertEqual(b12_ranked[4][0], "P402992")
            self.assertEqual(b12_ranked[3][1], b12_ranked[4][1])
            self.assertEqual(b12_ranked[3][2], b12_ranked[4][2])
            self.assertGreater(b12_ranked[4][1], b12_ranked[5][1])
            self.assertEqual(b12["expected_rows"][3][0], "P385320")
            self.assertEqual(b12["expected_rows"][4][0], "P402992")

            b20_top = conn.execute(
                """
                SELECT 100.0 * SUM(CASE WHEN r.rating = 1 THEN 1 ELSE 0 END) / COUNT(*)
                FROM product_info AS p
                JOIN reviews AS r ON r.product_id = p.product_id
                WHERE p.rating IS NOT NULL AND p.rating >= 4.0 AND r.rating IS NOT NULL
                GROUP BY p.product_id
                HAVING COUNT(*) >= 100
                ORDER BY 1 DESC, p.product_id ASC
                LIMIT 6
                """
            ).fetchall()
            self.assertEqual(b20_top[0][0], b20_top[1][0])
            self.assertGreater(b20_top[4][0], b20_top[5][0])
        finally:
            conn.close()
        after = {
            "finance": (_sha256("finance.db"), Path("finance.db").stat().st_mtime),
            "beauty": (_sha256("beauty.db"), Path("beauty.db").stat().st_mtime),
        }
        self.assertEqual(before, after)

    def test_schema_has_no_revenue_or_sales_year(self):
        conn = _readonly_beauty()
        try:
            columns = []
            for table in ("product_info", "reviews"):
                columns.extend(
                    row[1].lower()
                    for row in conn.execute(f"PRAGMA table_info({table})")
                )
            review_categories = {
                row[0]
                for row in conn.execute(
                    """
                    SELECT DISTINCT p.primary_category
                    FROM reviews AS r
                    JOIN product_info AS p ON p.product_id = r.product_id
                    """
                )
            }
        finally:
            conn.close()
        self.assertFalse(any("revenue" in column for column in columns))
        self.assertNotIn("sales", columns)
        self.assertNotIn("order_year", columns)
        self.assertEqual(review_categories, {"Skincare"})
        self.assertIn("online_only", columns)
        self.assertIn("sephora_exclusive", columns)
        self.assertIn("helpfulness", columns)
        self.assertIn("total_pos_feedback_count", columns)


if __name__ == "__main__":
    unittest.main()
