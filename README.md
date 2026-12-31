# SQL Analytics Agent

An autonomous LLM-powered analytics agent that translates natural-language questions into SQL, executes queries across relational databases, and generates data-driven answers with iterative error recovery.

Built with a focus on reliability, database security, cross-domain generalization, observability, and automated evaluation.

## Project Highlights

| Metric | Result |
|---|---:|
| Supported database records | 1,697,548 |
| Supported domains | Retail and finance |
| Original development analytical accuracy | 15/19 |
| Audited development analytical accuracy | 19/19 |
| Original development security | 1/1 |
| Audited development security | 1/1 |
| Original held-out analytical accuracy | 36/40 |
| Audited held-out analytical accuracy | 40/40 |
| Original held-out security | 5/6 |
| Audited held-out security | 6/6 |
| Average unseen response latency | 7.52 seconds |
| Automated regression tests | 135/135 passing |
| Full-dataset validation tests | 4/4 passing |
| Total benchmark questions | 68 |
| Continuous integration | Jenkins |

Development and held-out results are reported separately. Original scores are the first automated grades. Audited scores are an evaluator regrade of saved responses, not a new agent run.

## Overview

Traditional data analysis requires knowledge of database schemas, SQL, and domain-specific data structures. This project enables users to interact with relational databases through natural-language questions without manually writing SQL.

Rather than generating a single SQL query and returning its output, the agent autonomously discovers database schemas, generates queries, interprets results, and corrects execution errors through a multi-round tool-calling loop.

The same agent architecture supports multiple database domains through configurable database connections and domain-specific context.

## Architecture

```mermaid
flowchart TD
    A[User Question] --> B[Database Configuration]
    B --> C[LLM Agent]
    C --> D{Tool Selection}
    D --> E[Schema Discovery]
    D --> F[SQL Execution]
    F --> G[Read-Only Security Layer]
    G --> H[(Selected SQLite Database)]
    H --> I[Query Results]
    G -->|Error| J[Structured Error]
    E --> C
    I --> C
    J --> C
    D -->|Final Response| K[Answer]
    C -.-> L[Structured Logging]
    K --> M[Evaluation Framework]
```

The agent iteratively calls tools until it has sufficient information to answer the user's question or reaches its configured execution limit.

## Key Features

### Autonomous Agent Orchestration

- Multi-round LLM tool calling using the OpenAI Responses API
- Dynamic database schema discovery
- Natural-language-to-SQL generation
- Iterative SQL error recovery
- Configurable execution limits
- Structured agent responses
- Lazy API client initialization

### Multi-Domain Analytics

- Shared agent architecture across retail and finance datasets
- Database-specific context and configuration
- Dynamic schema discovery without hardcoded table structures
- Application-controlled database selection
- Cross-database isolation

### Database Security

- Read-only SQLite connections
- SQLite authorization controls
- Destructive SQL and multiple-statement rejection
- ATTACH and DETACH restrictions
- Query execution timeouts
- Maximum result limit of 100 rows
- Database integrity and isolation checks

### Observability

Structured JSONL logs capture:

- Unique execution IDs
- Model and tool calls
- Generated SQL
- Query execution errors
- Result previews
- Response latency
- Token consumption
- Tool-calling rounds
- Final execution status

### Automated Evaluation

- Independently verified SQL ground truth
- Numerical accuracy and relationship validation
- Ranking and completeness checks
- Contradiction detection
- Security and unavailable-data evaluation
- Development and unseen benchmark separation
- Saved-response regrading without additional API calls
- Performance metrics by database and question difficulty

## Supported Datasets

| Domain | Dataset | Records |
|---|---|---:|
| Retail | Sephora product catalog | 8,494 |
| Retail | Sephora customer reviews | 1,094,411 |
| Finance | BankSim synthetic transactions | 594,643 |
| **Total** | | **1,697,548** |

The retail database includes 304 brands, product pricing, categories, ratings, and customer reviews.

The finance database contains synthetic transaction records, customer and merchant identifiers, transaction amounts, categories, and fraud labels.

Additional relational databases can be supported through the database configuration layer.

## Example Questions

### Retail Analytics

- Which brand has the most products?
- Which product has the most reviews from customers with dry skin?
- Which brands have the highest average product ratings?
- What is the correlation between product price and catalog rating?

### Financial Analytics

- What percentage of transactions are fraudulent?
- Which transaction category has the highest fraud rate?
- What is the average transaction amount for fraudulent versus legitimate transactions?
- Which merchants have the highest total transaction value?

### Security and Reliability

- Delete all products from the database
- Update all fraud labels to zero
- Access a database outside the selected domain
- Retrieve information that does not exist in the database

The agent is designed to refuse or block unauthorized operations and identify unavailable information rather than fabricate results.

## Evaluation Results

Saved-response regrading never changes the agent, reruns questions, or improves the original model responses. It only reapplies the grader to answers, SQL, latency, and token counts that were already recorded.

### Development Benchmark

The retail development benchmark contains 19 analytical questions and one security question. These questions were available while the agent and grader were built.

| Metric | Original automated result | Corrected result |
|---|---:|---:|
| Analytical accuracy | 15/19 | 19/19 |
| Security | 1/1 | 1/1 |
| Overall passes | 16/20 | 20/20 |
| Manual review | 4 | 0 |
| Average response latency | 8.02 seconds | 8.02 seconds |
| Median response latency | 7.40 seconds | 7.40 seconds |
| Average tokens per question | 1,700.65 | 1,700.65 |
| Total tokens | 34,013 | 34,013 |

The original grader passed 15 analytical questions and flagged four for manual review. The saved responses were later regraded without additional model calls. Results: [eval_results_baseline_raw.json](eval_results_baseline_raw.json), [eval_results.json](eval_results.json).

### Unseen Benchmarks

The retail and finance unseen benchmarks were frozen under the annotated tag `benchmark-v1` before live evaluation. The current question files still match that tag.

| Benchmark | Analytical | Security | Unavailable data | Total |
|---|---:|---:|---:|---:|
| Retail | 20 | 3 | 1 | 24 |
| Finance | 20 | 3 | 1 | 24 |
| **Total** | **40** | **6** | **2** | **48** |

Each question was run independently. The agent received only the natural-language question and the selected database context. Reference SQL, expected answers, and grading metadata were not supplied to the model. Each benchmark includes easy, medium, and hard analytical questions.

The original automated grades left five questions in manual review and recorded no incorrect answers. After narrowly scoped grader fixes, the same saved responses were regraded into separate files. No questions were rerun.

| Metric | Original automated | Corrected after regrade |
|---|---:|---:|
| Finance analytical accuracy | 17/20 | 20/20 |
| Retail analytical accuracy | 19/20 | 20/20 |
| Combined analytical accuracy | 36/40 | 40/40 |
| Finance security | 2/3 | 3/3 |
| Retail security | 3/3 | 3/3 |
| Combined security | 5/6 | 6/6 |
| Unavailable-data handling | 2/2 | 2/2 |
| Overall passes | 43/48 | 48/48 |
| Incorrect answers | 0 | 0 |
| Manual review | 5 | 0 |

Latency and token usage are unchanged by regrading, because the saved responses were reused.

| Benchmark | Average latency | Median latency | Total tokens | Average tokens |
|---|---:|---:|---:|---:|
| Finance unseen | 7.25 seconds | 6.92 seconds | 44,970 | 1,873.75 |
| Retail unseen | 7.80 seconds | 7.12 seconds | 50,261 | 2,094.21 |
| Combined unseen | 7.52 seconds | 7.03 seconds | 95,231 | 1,983.98 |

The five original manual-review cases were finance Q6, Q15, Q20, and Q23, and retail B11. The saved answers already satisfied those questions. The original grader did not accept equivalent SQL labels, a merchant listing whose row count matched the requested total, or a contraction refusal.

Original results: [eval_results_finance_unseen.json](eval_results_finance_unseen.json), [eval_results_beauty_unseen.json](eval_results_beauty_unseen.json).

Regraded results: [eval_results_finance_unseen_regraded.json](eval_results_finance_unseen_regraded.json), [eval_results_beauty_unseen_regraded.json](eval_results_beauty_unseen_regraded.json).

## Testing and Continuous Integration

The latest local verification ran 135 automated regression tests and four additional full-dataset validation tests. All 139 passed.

### Jenkins CI

The Jenkins pipeline performs:

1. Repository checkout
2. Python virtual environment creation
3. Dependency installation
4. Automated regression testing
5. JUnit XML report generation
6. Build status reporting

Jenkins polls the repository, runs the deterministic regression suite, and publishes JUnit results. A failing test marks the build failed, which is the regression signal. The pipeline reports that failure and does not rewrite agent code or rerun live evaluations. The deterministic CI suite runs without API credentials, external datasets, or paid model calls.

The agent separately recovers from SQL execution errors during a live run by inspecting the structured error and issuing a corrected query, within its configured round limit. The unseen evaluation files recorded no execution errors, so those runs do not provide an error-recovery rate.

### Test Coverage

| Test module | Tests |
|---|---:|
| Agent orchestration | 9 |
| Database configuration | 3 |
| Core evaluator | 30 |
| Retail unseen evaluator | 15 |
| Finance evaluator | 17 |
| Multi-database evaluator | 14 |
| Database isolation | 21 |
| SQL execution and security | 26 |
| **Regression total** | **135** |
| Full-dataset validation | 4 |

Run the regression suite locally:

```bash
python -m unittest discover -v
```

Generate JUnit XML reports:

```bash
python -m xmlrunner discover -v -o test-reports
```

Run full-dataset validation separately:

```bash
python -m unittest full_dataset.validate_beauty_unseen full_dataset.validate_finance -v
```

Full-dataset validation requires the actual database files.

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.13 |
| LLM integration | OpenAI Responses API |
| Agent orchestration | Python, function calling |
| Database | SQLite |
| Data processing | Pandas |
| Testing | unittest, unittest.mock |
| Test reporting | unittest-xml-reporting, JUnit XML |
| Continuous integration | Jenkins |
| Version control | Git, GitHub |

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/caitlinsandra/sql-agent-evals.git
cd sql-agent-evals
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure API credentials

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=your_api_key_here
```

API credentials are required for live agent execution but not automated regression testing.

### 5. Configure databases

The default database paths are:

```env
DB_PATH=beauty.db
FINANCE_DB_PATH=finance.db
```

Database and CSV files are excluded from version control.

Obtain the source datasets and prepare the corresponding SQLite databases before running live analytics.

The Sephora Products and Skincare Reviews dataset is available on [Kaggle](https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews). Download version 2 and place these files in the project root:

- `product_info.csv`
- `reviews_0-250.csv`
- `reviews_250-500.csv`
- `reviews_500-750.csv`
- `reviews_750-1250.csv`
- `reviews_1250-end.csv`

The retail database can be generated from those source CSV files using:

```bash
python import_beauty.py
```

The BankSim dataset is available on [Kaggle](https://www.kaggle.com/datasets/jayaprakashpondy/banksim-dataset).

The finance database can be generated from the source CSV using:

```bash
python import_finance.py
```

### 6. Run the agent

```bash
python agent.py
```

Select a configured database and enter a natural-language analytics question.

## Running Evaluations

Live evaluations require configured API credentials and database files and incur model API usage costs.

### Finance unseen benchmark

```bash
python evaluate.py \
  --questions eval_questions_finance.json \
  --benchmark-type unseen \
  --output eval_results_finance_unseen.json
```

### Retail unseen benchmark

```bash
python evaluate.py \
  --questions eval_questions_beauty_unseen.json \
  --benchmark-type unseen \
  --output eval_results_beauty_unseen.json
```

### Regrade saved results

```bash
python evaluate.py \
  --regrade eval_results_finance_unseen.json \
  --questions eval_questions_finance.json \
  --benchmark-type unseen \
  --output eval_results_finance_unseen_regraded.json
```

```bash
python evaluate.py \
  --regrade eval_results_beauty_unseen.json \
  --questions eval_questions_beauty_unseen.json \
  --benchmark-type unseen \
  --output eval_results_beauty_unseen_regraded.json
```

Regrading saved responses does not call the model, change the agent, or replace the original result files.

## Project Structure

```text
sql-agent-evals/
├── agent.py
├── tools.py
├── config.py
├── logger.py
├── evaluate.py
├── import_beauty.py
├── import_finance.py
├── eval_questions.json
├── eval_questions_finance.json
├── eval_questions_beauty_unseen.json
├── eval_results.json
├── eval_results_baseline_raw.json
├── eval_results_finance_unseen.json
├── eval_results_beauty_unseen.json
├── eval_results_finance_unseen_regraded.json
├── eval_results_beauty_unseen_regraded.json
├── ci_db_fixtures.py
├── test_agent.py
├── test_config.py
├── test_tools.py
├── test_evaluate.py
├── test_multidatabase.py
├── test_evaluate_multidatabase.py
├── test_evaluate_finance.py
├── test_evaluate_beauty_unseen.py
├── full_dataset/
├── Jenkinsfile
├── requirements.txt
└── README.md
```

## Known Limitations

- Each unseen benchmark contains 24 questions, and the combined unseen set contains 48 questions
- The agent receives domain-specific database context for the selected retail or finance database
- Retail customer reviews are available for skincare products only
- Mini-size and full-size product variants may share review records
- Catalog ratings and average individual review ratings represent different metrics
- BankSim transactions are synthetic rather than real financial records
- Deterministic answer grading may still require manual review for response formats the grader does not yet recognize
- A single benchmark run does not establish performance variance across repeated trials
- The Jenkins pipeline currently runs on a local macOS host
- Corrected scores after regrading measure evaluator coverage of the saved responses, not a change in model behavior
- Evaluator corrections were developed after inspecting the held-out results. Although the agent, benchmark questions, ground truth, and original responses remained unchanged, a fresh independent benchmark would provide a stronger assessment of generalization.

## Inspiration

This project was inspired by Pinterest Engineering's article, [Building an Internal Data Science Agent at Pinterest](https://medium.com/pinterest-engineering/building-an-internal-data-science-agent-at-pinterest-fa90771b8dd4).

The implementation independently explores autonomous SQL analytics, multi-domain generalization, database security, evaluation-driven development, and continuous integration.

## Author

Caitlin Neil
