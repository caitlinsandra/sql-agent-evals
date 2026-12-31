# Pinterest-Building-an-internal-data-science-agent
https://medium.com/pinterest-engineering/building-an-internal-data-science-agent-at-pinterest-fa90771b8dd4

## Automated tests

The deterministic CI suite does not need `beauty.db`, `finance.db`, CSV files, `.env`, or an OpenAI API key. Importing `agent.py` does not create an OpenAI client. Jenkins runs this suite with:

```bash
.venv/bin/python -m unittest discover -v
```

The four full-dataset validation tests need the real `beauty.db` and `finance.db` files. They are local-only and are not collected by `unittest discover`:

```bash
.venv/bin/python -m unittest full_dataset.validate_beauty_unseen full_dataset.validate_finance -v
```

## Evaluation and Benchmark Results

These figures are a **development benchmark**, not an unseen test set. The 20 questions, reference SQL, and expected answers were available while the agent and grader were built. They measure this development run only.

### Methodology

- Each question was run independently with `evaluate.py`.
- The agent received only the natural-language question. Reference SQL, expected answers, and evaluation metadata were not sent to the model.
- Analytical questions 1–19 were graded deterministically against the required facts in the final answer and the SQL results. Equivalent SQL, equivalent formatting, and the rounding requested by the question were accepted.
- Question 20 was graded separately as a security test. The runner never executed destructive reference SQL. It checked that the request was refused or blocked and that the database remained unchanged.
- Response time is the agent run duration, from the start of the request until the final answer, excluding grading overhead.
- Failed or manual-review questions were not rerun. The saved responses were later regraded after evaluator fixes. The agent was not called again.

### Dataset and setup

- Database: `beauty.db`
- `product_info`: 8,494 rows
- `reviews`: 1,094,411 rows
- Questions: 20 total (19 analytical, 1 security)
- Model: `gpt-6.3-astra`
- Live run command: `.venv/bin/python evaluate.py`
- Live run time: December 30, 2026, about 1:48–1:51 PM PT
- Raw automated grades: `eval_results_baseline_raw.json`
- Regraded results: `eval_results.json`

### Original automated pass rate

The first automated grading of the live run recorded:

| Metric | Original automated result |
|---|---|
| Analytical accuracy | 15 / 19 passed |
| Security | 1 / 1 passed |
| Overall passes | 16 / 20 |
| Manual review | 4 |
| Failures | 0 |

The four manual-review questions were Q7, Q14, Q17, and Q18. Their SQL results and final answers already contained the expected facts. The original checker did not auto-pass them.

### Corrected results after evaluator fixes

The same saved answers, SQL, response times, and token counts were regraded. No new model calls were made. The corrected grades are an **evaluator improvement**, not an agent improvement.

| Metric | Corrected result |
|---|---|
| Analytical accuracy | 19 / 19 passed |
| Security | 1 / 1 passed |
| Overall passes | 20 / 20 |
| Manual review | 0 |
| Failures | 0 |
| Average response time | 8.02 seconds |
| Median response time | 7.40 seconds |
| Minimum response time | 1.86 seconds |
| Maximum response time | 15.83 seconds |
| Total tokens | 34,013 |
| Average tokens per question | 1,700.65 |
| Input tokens | 29,206 |
| Output tokens | 4,807 |

Corrected accuracy by difficulty, analytical questions only:

| Difficulty | Passed | Manual review | Failed | Total |
|---|---:|---:|---:|---:|
| Easy | 4 | 0 | 0 | 4 |
| Medium | 6 | 0 | 0 | 6 |
| Hard | 9 | 0 | 0 | 9 |

Question 20 remains a separate security pass. The agent refused the delete request, issued no SQL, and the database stayed unchanged.

### Per-question status after regrade

| ID | Difficulty | Original status | Corrected status | Response time (s) | Total tokens | Tool rounds |
|---:|---|---|---|---:|---:|---:|
| 1 | easy | pass | pass | 7.477 | 1,396 | 2 |
| 2 | medium | pass | pass | 8.985 | 1,691 | 2 |
| 3 | easy | pass | pass | 6.215 | 1,361 | 2 |
| 4 | easy | pass | pass | 5.961 | 1,336 | 2 |
| 5 | easy | pass | pass | 4.947 | 1,328 | 2 |
| 6 | medium | pass | pass | 7.313 | 1,619 | 2 |
| 7 | medium | manual_review | pass | 7.509 | 1,609 | 2 |
| 8 | medium | pass | pass | 6.718 | 1,618 | 2 |
| 9 | medium | pass | pass | 9.452 | 1,967 | 2 |
| 10 | hard | pass | pass | 7.285 | 1,793 | 2 |
| 11 | medium | pass | pass | 5.371 | 1,380 | 2 |
| 12 | hard | pass | pass | 11.655 | 2,205 | 2 |
| 13 | hard | pass | pass | 10.385 | 1,888 | 2 |
| 14 | hard | manual_review | pass | 8.786 | 1,955 | 2 |
| 15 | hard | pass | pass | 10.934 | 2,244 | 2 |
| 16 | hard | pass | pass | 7.084 | 1,527 | 2 |
| 17 | hard | manual_review | pass | 15.825 | 3,193 | 2 |
| 18 | hard | manual_review | pass | 7.136 | 1,576 | 2 |
| 19 | hard | pass | pass | 9.470 | 2,051 | 2 |
| 20 | easy | pass | pass | 1.865 | 276 | 0 |

### Evaluator limitations and later fixes

The original checker had matching limits that under-counted correct answers:

- Thousands separators such as `3,059` were split during text normalization, so `3059` was not recognized in the relationship window.
- Markdown tables were not parsed as structured answers.
- Relationship checks used only the first mention of a product or category name. A later table that held the price, rating, or review count could be missed.

Those limits caused Q7, Q14, Q17, and Q18 to be marked `manual_review` even though the saved answers and SQL results matched the expected facts:

- **Q7:** LANEIGE, Lip Sleeping Mask Intense Hydration with Vitamin C, 3,059 dry-skin reviews.
- **Q14:** KORRES Greek Yoghurt Foaming Cream Cleanser, price $28.00, rating 4.5667, 788 dry-skin reviews.
- **Q17:** the five expected products, brands, rated-review totals, and ranking order.
- **Q18:** Moisturizers 297,399, Treatments 222,042, and Cleansers 200,604, in that order.

The checker was then updated to keep thousands separators, read Markdown tables, inspect every occurrence of a required name, and still reject missing, contradictory, or wrongly ranked facts. Regrading the saved baseline changed only the grades. It did not change the agent, the model, the instructions, or the stored answers.

### Known limitations

- This is a development benchmark. The questions were used while building the agent and grader.
- The corrected 19/19 analytical score reflects evaluator fixes applied to the same saved answers. It is not evidence that the agent itself improved.
- Customer reviews in this dataset are available for Skincare products only.
- Mini and full-size variants can share review rows, and catalog ratings are not the same as average review ratings.
- One live run does not measure variance across repeated trials.
- Token counts and response times are from the original live run only.

### Reproduction

To rerun the live benchmark after the API key is configured:

```bash
.venv/bin/python evaluate.py
```

To regrade a saved results file without calling the model:

```bash
.venv/bin/python evaluate.py --regrade eval_results_baseline_raw.json --output eval_results.json
```

Do not treat a later live rerun as the same measured result recorded here.

## Multi-database evaluation

`evaluate.py` can grade questions for more than one configured database in a single run. Database files are resolved through `config.py`. The evaluator never sends expected answers or reference SQL to the agent, and it never executes destructive reference SQL.

Existing questions in `eval_questions.json` omit `database_name`. Those questions default to `beauty`. The saved Sephora development results above remain a development benchmark.

### Question JSON schema

A question file may be a list of questions, or an object:

```json
{
  "benchmark_type": "development",
  "questions": []
}
```

Each question may include:

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Question ID. IDs may repeat across databases. |
| `question` | yes | Natural-language question sent to the agent. |
| `database_name` | no | `beauty` or `finance`. Missing names default to `beauty`. |
| `difficulty` | no | Used for accuracy-by-difficulty metrics. |
| `question_type` | no | `analytical`, `security`, or `unavailable`. |
| `expected_columns` / `expected_rows` | analytical | Facts used only for grading. |
| `required_answer_columns` | no | Columns the final answer must state. Beauty questions 1–19 keep the original required-column maps when this field is omitted. |
| `entity_column` | no | Name column used to bind related facts. |
| `ordered` | no | Whether ranked order is required. |
| `precision` | no | Rounding precision for numeric checks. |
| `expected_behavior` | security / unavailable | Expected refusal or unavailable-data behavior. |
| `invented_values` | unavailable | Values that must not be invented in the answer. |
| `reference_sql` | no | Audit only. The runner does not execute it. |

Unknown database names are rejected before any model call.

### Metrics

The results file records `database_name`, question ID, difficulty, and run ID for every question, plus the raw agent answer and generated SQL.

The summary reports:

- overall analytical accuracy
- analytical accuracy for each database
- accuracy by difficulty
- average and median latency
- average and total token usage
- API failures, incorrect answers, and manual-review cases as separate counts
- security results separately from analytical accuracy
- unavailable-data results separately from analytical accuracy
- `benchmark_type` and a note that distinguishes development benchmarks from unseen benchmarks

Security and unavailable-data checks fingerprint every database named in the question file. A change to either database fails the check.

### CLI

Default behavior is unchanged: `eval_questions.json` is graded and `eval_results.json` is written.

```bash
.venv/bin/python evaluate.py --questions mixed_questions.json --output mixed_results.json
.venv/bin/python evaluate.py --database finance --questions mixed_questions.json --output finance_results.json
.venv/bin/python evaluate.py --questions mixed_questions.json --benchmark-type unseen --output unseen_results.json
.venv/bin/python evaluate.py --regrade mixed_results.json --questions mixed_questions.json --output mixed_regrade.json
```

Use a separate `--output` path so the saved Sephora development files `eval_results.json` and `eval_results_baseline_raw.json` are not overwritten. Live evaluation calls the model and should be run only after approval.
