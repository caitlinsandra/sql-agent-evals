# SQL Analytics Agent

An autonomous LLM-powered analytics agent that translates natural-language questions into SQL, executes queries across relational databases, and generates data-driven answers with iterative error recovery.

Built with a focus on reliability, database security, cross-domain generalization, observability, and automated evaluation.

## Project Highlights

| Metric | Result |
|---|---:|
| Supported database records | 1,697,548 |
| Supported domains | Retail and finance |
| Development analytical accuracy | 100% (19/19) |
| Average development response latency | 8.02 seconds |
| Automated CI regression tests | 131/131 passing |
| Full-dataset validation tests | 4/4 passing |
| Total benchmark questions | 68 |
| Continuous integration | Jenkins |

Development benchmark results are reported separately from unseen evaluation results.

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

### Development Benchmark

The initial retail development benchmark contains 19 analytical questions and one security question.

| Metric | Result |
|---|---:|
| Analytical accuracy | 19/19 (100%) |
| Security | 1/1 |
| Average response latency | 8.02 seconds |
| Median response latency | 7.40 seconds |
| Average tokens per question | 1,700.65 |
| Total tokens | 34,013 |

The original automated grader passed 15 analytical questions and flagged four for manual review. Improvements to numerical normalization, Markdown table parsing, and relationship validation resolved these grading limitations.

The original saved responses were regraded without additional model calls. The corrected score reflects an evaluator improvement, not an improvement to the agent itself.

These questions were available during development and do not measure unseen generalization.

### Unseen Benchmarks

Two additional benchmarks have been prepared and frozen before live evaluation.

| Benchmark | Analytical | Security | Unavailable Data | Total |
|---|---:|---:|---:|---:|
| Retail | 20 | 3 | 1 | 24 |
| Finance | 20 | 3 | 1 | 24 |
| **Total** | **40** | **6** | **2** | **48** |

Each benchmark includes easy, medium, and hard analytical questions.

Reference SQL and expected answers are used exclusively for evaluation and are not supplied to the agent during execution.

**Status:** Live unseen evaluation pending.

## Testing and Continuous Integration

The project includes 131 automated regression tests and four additional full-dataset validation tests.

### Jenkins CI

The Jenkins pipeline performs:

1. Repository checkout
2. Python virtual environment creation
3. Dependency installation
4. Automated regression testing
5. JUnit XML report generation
6. Build status reporting

Latest verified build:

| Metric | Result |
|---|---:|
| Jenkins build | #4 |
| Passed tests | 131 |
| Failed tests | 0 |
| Skipped tests | 0 |
| Test execution time | 1.7 seconds |

The deterministic CI suite runs without API credentials, external datasets, or paid model calls.

### Test Coverage

| Test Module | Tests |
|---|---:|
| Agent orchestration | 9 |
| Database configuration | 3 |
| Core evaluator | 30 |
| Retail evaluator | 14 |
| Finance evaluator | 14 |
| Multi-database evaluator | 14 |
| Database isolation | 21 |
| SQL execution and security | 26 |
| **Total** | **131** |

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

### Regrade existing development results

```bash
python evaluate.py \
  --regrade eval_results_baseline_raw.json \
  --output eval_results_development_regrade.json
```

Regrading saved responses does not require additional model calls.

## Project Structure

```text
sql-agent-evals/
├── agent.py
├── tools.py
├── config.py
├── logger.py
├── evaluate.py
├── import_finance.py
├── eval_questions.json
├── eval_questions_finance.json
├── eval_questions_beauty_unseen.json
├── eval_results.json
├── eval_results_baseline_raw.json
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

- Retail customer reviews are available for skincare products only
- Mini-size and full-size product variants may share review records
- Catalog ratings and average individual review ratings represent different metrics
- BankSim transactions are synthetic rather than real financial records
- Deterministic answer grading may require manual review for ambiguous response formats
- A single benchmark run does not establish performance variance across repeated trials
- The Jenkins pipeline currently runs on a local macOS host
- The current development benchmark does not establish unseen generalization performance

## Inspiration

This project was inspired by Pinterest Engineering's article, [Building an Internal Data Science Agent at Pinterest](https://medium.com/pinterest-engineering/building-an-internal-data-science-agent-at-pinterest-fa90771b8dd4).

The implementation independently explores autonomous SQL analytics, multi-domain generalization, database security, evaluation-driven development, and continuous integration.

## Author

Caitlin Neil
