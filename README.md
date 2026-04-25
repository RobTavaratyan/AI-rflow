# AI-rflow

An AI agent that automatically diagnoses Apache Airflow task failures, classifies errors using the Claude API, and takes corrective action — retry, notify, auto-fix code, or escalate to a human.

## How it works

```
DAG fails → on_failure_callback → fetch logs → Claude API → action (retry / fix / notify / escalate)
```

The agent plugs into any Airflow deployment via a single `on_failure_callback`. It reads task logs, sanitizes PII, builds a structured prompt, and asks Claude to classify the failure and suggest a fix.

## Repository structure

```
AI-rflow/
├── ai-rflow/          # pip-installable Python package (the agent itself)
└── airflow-sandbox/   # Docker Compose demo environment (Airflow + PostgreSQL)
```

- **[ai-rflow/](ai-rflow/README.md)** — install docs, configuration reference, quickstart
- **[airflow-sandbox/](airflow-sandbox/README.md)** — local demo with 9 test failure scenarios

## Quick start

```bash
# 1. Start the sandbox
cd airflow-sandbox
cp .env.example .env          # fill in ANTHROPIC_API_KEY and SLACK_BOT_TOKEN
docker compose up -d

# 2. Open Airflow UI at http://localhost:8080 (airflow / airflow)
#    Trigger any test DAG — the agent handles the failure automatically
```

## Test scenarios

| DAG | Error type | Agent action |
|-----|-----------|-------------|
| `test_transient_error` | ConnectionError | retry |
| `test_sql_syntax_error` | SQL SyntaxError | fix_and_retry |
| `test_oom_error` | MemoryError | escalate |
| `test_data_quality_error` | ValueError | notify |
| `test_fixable_column_error` | SQL column typo | fix_and_retry |
| `test_fixable_table_error` | SQL table typo | fix_and_retry |
| `test_fixable_date_format` | Wrong date format | fix_and_retry |
| `test_etl_pipeline` | Validation failure | fix_and_retry |
| `test_escalate_error` | Ambiguous critical error | escalate |

## Stack

- Python 3.11 · Apache Airflow 2.9 · PostgreSQL 15
- Claude API (Anthropic SDK) · Slack Bot API
- Docker Compose · pytest
