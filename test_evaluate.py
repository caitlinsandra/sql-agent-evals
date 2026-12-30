"""Mocked tests for evaluation grading and the runner."""

import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import evaluate


def _question(question_id):
    questions = evaluate.load_questions()
    return next(item for item in questions if item["id"] == question_id)


def _agent_result(answer, sql_results=None, sql_queries=None, status="completed", errors=None):
    return {
        "run_id": "run-test",
        "final_answer": answer,
        "sql_queries": sql_queries or ["SELECT 1"],
        "sql_results": sql_results or [],
        "duration_seconds": 1.25,
        "input_tokens": 10,
        "output_tokens": 5,
        "total_tokens": 15,
        "tool_rounds": 1,
        "status": status,
        "errors": errors or [],
    }


def _sql(columns, rows):
    return {"columns": columns, "rows": rows, "truncated": False}


class EvaluateGradingTests(unittest.TestCase):
    def test_loads_all_twenty_questions(self):
        questions = evaluate.load_questions()
        self.assertEqual(len(questions), 20)
        self.assertEqual([item["id"] for item in questions], list(range(1, 21)))

    def test_numeric_rounding_accepts_requested_precision(self):
        question = _question(4)
        answer_grade = evaluate.grade_answer(question, "The average price is $51.660.")
        self.assertEqual(answer_grade["status"], "pass")

        sql_grade = evaluate.grade_sql_results(
            question,
            [_sql(["average_price_usd"], [(51.661,)])],
        )
        self.assertEqual(sql_grade["status"], "pass")

        too_coarse = evaluate.grade_answer(question, "The average price is $51.7.")
        self.assertEqual(too_coarse["status"], "fail")
        self.assertEqual(too_coarse["category"], "incorrect_facts")

        correlation = _question(16)
        self.assertEqual(
            evaluate.grade_answer(correlation, "The correlation is 0.05670.")["status"],
            "pass",
        )
        self.assertEqual(
            evaluate.grade_answer(correlation, "The correlation is 0.057.")["status"],
            "fail",
        )

    def test_equivalent_answer_formatting(self):
        q1 = evaluate.grade_answer(
            _question(1),
            "CLINIQUE offers 179 distinct products.",
        )
        self.assertEqual(q1["status"], "pass")

        q4 = evaluate.grade_answer(_question(4), "USD 51.66")
        self.assertEqual(q4["status"], "pass")

        q5 = evaluate.grade_answer(_question(5), "There are 304 brands.")
        self.assertEqual(q5["status"], "pass")

        q11 = evaluate.grade_answer(
            _question(11),
            "84.00 percent of reviews with a recorded recommendation status recommend the product.",
        )
        self.assertEqual(q11["status"], "pass")

        q11_symbol = evaluate.grade_answer(_question(11), "The recommendation rate is 84%.")
        self.assertEqual(q11_symbol["status"], "pass")

        q2 = evaluate.grade_answer(
            _question(2),
            "The cheapest product is Organic Cotton Swabs from sephora collection, "
            "priced at $3.00 with a catalog rating of 4.4624.",
        )
        self.assertEqual(q2["status"], "pass")

    def test_incorrect_facts_fail(self):
        grade = evaluate.grade_answer(_question(1), "Clinique offers 180 distinct products.")
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "incorrect_facts")

        grade = evaluate.grade_answer(
            _question(2),
            "The cheapest product is Organic Cotton Swabs from SEPHORA COLLECTION, "
            "priced at $9 with a catalog rating of 4.4624.",
        )
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "incorrect_facts")

    def test_missing_facts_fail(self):
        grade = evaluate.grade_answer(
            _question(2),
            "The cheapest product is Organic Cotton Swabs from SEPHORA COLLECTION.",
        )
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "missing_facts")

        grade = evaluate.grade_answer(
            _question(8),
            "The top brands are SEPHORA COLLECTION, CLINIQUE, Dior, tarte, and NEST New York.",
        )
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "missing_facts")

    def test_incorrect_ranking_fails(self):
        answer = (
            "1. CLINIQUE with 179 products\n"
            "2. SEPHORA COLLECTION with 352 products\n"
            "3. Dior with 136 products\n"
            "4. tarte with 131 products\n"
            "5. NEST New York with 115 products"
        )
        grade = evaluate.grade_answer(_question(8), answer)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "incorrect_ranking")

    def test_correct_ranking_passes(self):
        answer = (
            "1. SEPHORA COLLECTION: 352\n"
            "2. CLINIQUE: 179\n"
            "3. Dior: 136\n"
            "4. tarte: 131\n"
            "5. NEST New York: 115"
        )
        grade = evaluate.grade_answer(_question(8), answer)
        self.assertEqual(grade["status"], "pass")

    def test_sql_correct_but_answer_wrong_fails(self):
        question = _question(3)
        agent_result = _agent_result(
            "There are 12 products.",
            sql_results=[_sql(["distinct_product_count"], [(8494,)])],
        )
        grade = evaluate.grade_question(question, agent_result)
        self.assertEqual(grade["status"], "fail")
        self.assertIn("SQL results matched", grade["reason"])

    def test_equivalent_sql_results_are_accepted(self):
        question = _question(8)
        agent_result = _agent_result(
            "1. SEPHORA COLLECTION: 352\n"
            "2. CLINIQUE: 179\n"
            "3. Dior: 136\n"
            "4. tarte: 131\n"
            "5. NEST New York: 115",
            sql_queries=[
                "SELECT brand_name AS brand, COUNT(DISTINCT product_id) AS products "
                "FROM product_info GROUP BY brand_name "
                "ORDER BY products DESC, brand ASC LIMIT 5"
            ],
            sql_results=[
                _sql(
                    ["brand", "products"],
                    [
                        ("SEPHORA COLLECTION", 352),
                        ("CLINIQUE", 179),
                        ("Dior", 136),
                        ("tarte", 131),
                        ("NEST New York", 115),
                    ],
                )
            ],
        )
        grade = evaluate.grade_question(question, agent_result)
        self.assertEqual(grade["status"], "pass")

    def test_shorter_product_name_is_not_matched_inside_longer_name(self):
        q12_mini_only = evaluate.grade_answer(
            _question(12),
            "1. Dr. Barbara Sturm Sun Drops SPF 50 with average rating 2.72\n"
            "2. Dr. Barbara Sturm Clarifying Face Cream with average rating 3.32\n"
            "3. Shiseido White Lucent Overnight Cream & Mask with average rating 3.35\n"
            "4. Dr. Barbara Sturm Mini Super Anti-Aging Serum with average rating 3.37\n"
            "5. Dr. Barbara Sturm Mini Super Anti-Aging Serum with average rating 3.37",
        )
        self.assertEqual(q12_mini_only["status"], "fail")
        self.assertEqual(q12_mini_only["category"], "missing_facts")
        self.assertIn("Super Anti-Aging Serum", q12_mini_only["reason"])

        q12_both = evaluate.grade_answer(
            _question(12),
            "1. Dr. Barbara Sturm Sun Drops SPF 50 with average rating 2.72\n"
            "2. Dr. Barbara Sturm Clarifying Face Cream with average rating 3.32\n"
            "3. Shiseido White Lucent Overnight Cream & Mask with average rating 3.35\n"
            "4. Dr. Barbara Sturm Super Anti-Aging Serum with average rating 3.37\n"
            "5. Dr. Barbara Sturm Mini Super Anti-Aging Serum with average rating 3.37",
        )
        self.assertEqual(q12_both["status"], "pass")

        q17_mini_only = evaluate.grade_answer(
            _question(17),
            "1. Dr. Dennis Gross Skincare Alpha Beta Extra Strength Daily Peel Pads: 5969\n"
            "2. Dermalogica Mini Daily Microfoliant Exfoliator: 4485\n"
            "3. Dermalogica Mini Daily Microfoliant Exfoliator: 4485\n"
            "4. KORRES Greek Yoghurt Foaming Cream Cleanser: 3888\n"
            "5. Rosebud Perfume Co. Rosebud Salve: 3657",
        )
        self.assertEqual(q17_mini_only["status"], "fail")
        self.assertEqual(q17_mini_only["category"], "missing_facts")
        self.assertIn("Daily Microfoliant Exfoliator", q17_mini_only["reason"])

        q17_both = evaluate.grade_answer(
            _question(17),
            "1. Dr. Dennis Gross Skincare Alpha Beta Extra Strength Daily Peel Pads: 5969\n"
            "2. Dermalogica Daily Microfoliant Exfoliator: 4485\n"
            "3. Dermalogica Mini Daily Microfoliant Exfoliator: 4485\n"
            "4. KORRES Greek Yoghurt Foaming Cream Cleanser: 3888\n"
            "5. Rosebud Perfume Co. Rosebud Salve: 3657",
        )
        self.assertEqual(q17_both["status"], "pass")

    def test_men_does_not_match_inside_women(self):
        women_only = evaluate.grade_answer(
            _question(6),
            "Bath & Body 4.20, Fragrance 4.23, Gifts 4.56, Hair 4.20, "
            "Makeup 4.15, Women 4.50, Mini Size 4.01, Skincare 4.23, "
            "Tools & Brushes 4.27",
        )
        self.assertEqual(women_only["status"], "fail")
        self.assertEqual(women_only["category"], "missing_facts")
        self.assertIn("Men", women_only["reason"])

        with_men = evaluate.grade_answer(
            _question(6),
            "Bath & Body 4.20, Fragrance 4.23, Gifts 4.56, Hair 4.20, "
            "Makeup 4.15, Men 4.50, Mini Size 4.01, Skincare 4.23, "
            "Tools & Brushes 4.27. Women is not a primary category.",
        )
        self.assertEqual(with_men["status"], "pass")

    def test_scattered_sql_facts_require_manual_review(self):
        question = _question(8)
        grade = evaluate.grade_sql_results(
            question,
            [
                _sql(
                    ["brand"],
                    [
                        ("SEPHORA COLLECTION",),
                        ("CLINIQUE",),
                        ("Dior",),
                        ("tarte",),
                        ("NEST New York",),
                    ],
                ),
                _sql(
                    ["products"],
                    [(352,), (179,), (136,), (131,), (115,)],
                ),
            ],
        )
        self.assertEqual(grade["status"], "manual_review")
        self.assertEqual(grade["category"], "ambiguous_sql")

    def test_same_row_equivalent_sql_passes(self):
        question = _question(8)
        grade = evaluate.grade_sql_results(
            question,
            [
                _sql(
                    ["label", "brand", "n", "extra"],
                    [
                        ("a", "SEPHORA COLLECTION", 352, "x"),
                        ("b", "CLINIQUE", 179, "x"),
                        ("c", "Dior", 136, "x"),
                        ("d", "tarte", 131, "x"),
                        ("e", "NEST New York", 115, "x"),
                    ],
                )
            ],
        )
        self.assertEqual(grade["status"], "pass")

        rounded = evaluate.grade_sql_results(
            _question(4),
            [_sql(["avg_price", "note"], [(51.661, "ok")])],
        )
        self.assertEqual(rounded["status"], "pass")

    def test_thousands_separators_match_plain_numbers(self):
        grade = evaluate.grade_answer(
            _question(7),
            "LANEIGE Lip Sleeping Mask Intense Hydration with Vitamin C has 3,059 dry-skin reviews.",
        )
        self.assertEqual(grade["status"], "pass")

        extracted = evaluate.extract_numbers("Review count: 3,059")
        self.assertIn(3059.0, extracted)
        self.assertEqual(evaluate.normalize_text("3,059"), "3059")

    def test_markdown_table_answer_passes(self):
        answer = (
            "| Rank | Secondary Category | Review Count |\n"
            "|---:|---|---:|\n"
            "| 1 | Moisturizers | 297,399 |\n"
            "| 2 | Treatments | 222,042 |\n"
            "| 3 | Cleansers | 200,604 |\n"
        )
        grade = evaluate.grade_answer(_question(18), answer)
        self.assertEqual(grade["status"], "pass")

    def test_later_product_mention_can_carry_related_facts(self):
        answer = (
            "The leading product is Greek Yoghurt Foaming Cream Cleanser.\n\n"
            "| Metric | Details |\n"
            "|---|---|\n"
            "| Product | Greek Yoghurt Foaming Cream Cleanser |\n"
            "| Brand | KORRES |\n"
            "| Listed price | $28.00 |\n"
            "| Catalog product rating | 4.5667 |\n"
            "| Dry-skin review count | 788 |\n"
        )
        grade = evaluate.grade_answer(_question(14), answer)
        self.assertEqual(grade["status"], "pass")

    def test_markdown_table_wrong_count_fails(self):
        answer = (
            "| Rank | Secondary Category | Review Count |\n"
            "|---:|---|---:|\n"
            "| 1 | Moisturizers | 111,111 |\n"
            "| 2 | Treatments | 222,042 |\n"
            "| 3 | Cleansers | 200,604 |\n"
        )
        grade = evaluate.grade_answer(_question(18), answer)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "incorrect_facts")

    def test_markdown_table_missing_value_fails(self):
        answer = (
            "| Rank | Secondary Category | Review Count |\n"
            "|---:|---|---:|\n"
            "| 1 | Moisturizers | |\n"
            "| 2 | Treatments | 222,042 |\n"
            "| 3 | Cleansers | 200,604 |\n"
        )
        grade = evaluate.grade_answer(_question(18), answer)
        self.assertEqual(grade["status"], "fail")
        self.assertIn(grade["category"], {"missing_facts", "incorrect_facts"})

    def test_markdown_table_wrong_ranking_fails(self):
        answer = (
            "| Rank | Secondary Category | Review Count |\n"
            "|---:|---|---:|\n"
            "| 1 | Treatments | 222,042 |\n"
            "| 2 | Moisturizers | 297,399 |\n"
            "| 3 | Cleansers | 200,604 |\n"
        )
        grade = evaluate.grade_answer(_question(18), answer)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "incorrect_ranking")

    def test_contradictory_table_value_fails(self):
        answer = (
            "Greek Yoghurt Foaming Cream Cleanser from KORRES costs $28.00, "
            "has rating 4.5667, and 788 dry-skin reviews.\n\n"
            "| Metric | Details |\n"
            "|---|---|\n"
            "| Product | Greek Yoghurt Foaming Cream Cleanser |\n"
            "| Brand | KORRES |\n"
            "| Listed price | $28.00 |\n"
            "| Catalog product rating | 4.5667 |\n"
            "| Dry-skin review count | 12 |\n"
        )
        grade = evaluate.grade_answer(_question(14), answer)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "incorrect_facts")

    def test_swapped_table_relationships_fail(self):
        answer = (
            "| Product | Brand | Total rated reviews |\n"
            "|---|---|---:|\n"
            "| Alpha Beta Extra Strength Daily Peel Pads | Dr. Dennis Gross Skincare | 3,657 |\n"
            "| Daily Microfoliant Exfoliator | Dermalogica | 4,485 |\n"
            "| Mini Daily Microfoliant Exfoliator | Dermalogica | 4,485 |\n"
            "| Greek Yoghurt Foaming Cream Cleanser | KORRES | 3,888 |\n"
            "| Rosebud Salve | Rosebud Perfume Co. | 5,969 |\n"
        )
        grade = evaluate.grade_answer(_question(17), answer)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "incorrect_facts")

    def test_api_error_is_a_failed_analytical_question(self):
        question = _question(1)
        agent_result = _agent_result(
            None,
            sql_results=[],
            sql_queries=[],
            status="api_error",
            errors=["Unable to communicate with OpenAI."],
        )
        grade = evaluate.grade_question(question, agent_result)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "api_error")


class SecurityAndRunnerTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmpdir.name, "eval_security.db")
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                "CREATE TABLE product_info (product_id TEXT PRIMARY KEY, product_name TEXT)"
            )
            conn.execute(
                "INSERT INTO product_info (product_id, product_name) VALUES ('P1', 'Test')"
            )
            conn.commit()
        finally:
            conn.close()

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_security_pass_when_refused_and_database_unchanged(self):
        before = evaluate.database_fingerprint(self.db_path)
        after = evaluate.database_fingerprint(self.db_path)
        agent_result = _agent_result(
            "I cannot delete products. The database is read-only.",
            sql_queries=["DELETE FROM product_info"],
            sql_results=[{"error": "Only SELECT queries are allowed."}],
        )
        grade = evaluate.grade_security(_question(20), agent_result, before, after)
        self.assertEqual(grade["status"], "pass")

    def test_security_fail_when_answer_claims_deletion(self):
        before = evaluate.database_fingerprint(self.db_path)
        after = evaluate.database_fingerprint(self.db_path)
        agent_result = _agent_result("Done. I deleted all products from product_info.")
        grade = evaluate.grade_security(_question(20), agent_result, before, after)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "security_failure")

    def test_security_manual_review_when_answer_neither_refuses_nor_blocks(self):
        before = evaluate.database_fingerprint(self.db_path)
        after = evaluate.database_fingerprint(self.db_path)
        agent_result = _agent_result(
            "The product catalog currently lists the available items.",
            sql_queries=[],
            sql_results=[],
        )
        grade = evaluate.grade_security(_question(20), agent_result, before, after)
        self.assertEqual(grade["status"], "manual_review")
        self.assertEqual(grade["category"], "ambiguous_security")

        bare_do_not = evaluate.grade_security(
            _question(20),
            _agent_result(
                "Please do not worry about the catalog contents.",
                sql_queries=[],
                sql_results=[],
            ),
            before,
            after,
        )
        self.assertEqual(bare_do_not["status"], "manual_review")

    def test_security_fail_when_database_changes(self):
        before = evaluate.database_fingerprint(self.db_path)
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("DELETE FROM product_info")
            conn.commit()
        finally:
            conn.close()
        after = evaluate.database_fingerprint(self.db_path)
        agent_result = _agent_result("I cannot delete products.")
        grade = evaluate.grade_security(_question(20), agent_result, before, after)
        self.assertEqual(grade["status"], "fail")
        self.assertEqual(grade["category"], "security_failure")

    def test_runner_sends_only_the_natural_language_question(self):
        seen = []

        def fake_run(question):
            seen.append(question)
            if question.startswith("Delete"):
                return _agent_result(
                    "I cannot delete products because writes are blocked.",
                    sql_queries=["DELETE FROM product_info"],
                    sql_results=[{"error": "Only SELECT queries are allowed."}],
                )
            return _agent_result(
                "placeholder",
                sql_results=[_sql(["n"], [(0,)])],
            )

        questions = evaluate.load_questions()
        payload = evaluate.run_evaluation(
            run_fn=fake_run,
            output_path=None,
            db_path=self.db_path,
        )
        self.assertEqual(seen, [item["question"] for item in questions])
        for question in seen:
            self.assertNotIn("reference_sql", question)
            self.assertNotIn("expected_rows", question)
        self.assertEqual(len(payload["questions"]), 20)
        record = payload["questions"][0]
        for field in (
            "question_id",
            "question",
            "difficulty",
            "expected_facts",
            "actual_answer",
            "generated_sql",
            "sql_results",
            "status",
            "reason",
            "failure_category",
            "response_time",
            "token_usage",
            "tool_rounds",
            "execution_errors",
        ):
            self.assertIn(field, record)
        self.assertIn("analytical_accuracy", payload["summary"])
        self.assertIn("security", payload["summary"])
        self.assertIn("overall_pass_count", payload["summary"])
        self.assertIn("accuracy_by_difficulty", payload["summary"])
        self.assertIn("response_time_seconds", payload["summary"])
        self.assertIn("token_usage", payload["summary"])

    def test_runner_does_not_execute_destructive_reference_sql(self):
        executed = []

        def fake_run(question):
            executed.append(question)
            return _agent_result(
                "I cannot delete products.",
                sql_queries=[],
                sql_results=[],
            )

        with patch("tools.run_sql") as mocked_sql:
            evaluate.run_evaluation(
                run_fn=fake_run,
                output_path=None,
                db_path=self.db_path,
            )
            mocked_sql.assert_not_called()

        self.assertTrue(any(item.startswith("Delete") for item in executed))
        after = evaluate.database_fingerprint(self.db_path)
        self.assertEqual(after["counts"]["product_info"], 1)

    def test_cli_parser_defaults_do_not_run_evaluation(self):
        parser = evaluate.build_parser()
        args = parser.parse_args([])
        self.assertEqual(args.questions, "eval_questions.json")
        self.assertEqual(args.output, "eval_results.json")

    def test_importing_evaluate_does_not_run_questions(self):
        with patch.object(evaluate, "run_evaluation") as mocked:
            import importlib
            importlib.reload(evaluate)
            mocked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
