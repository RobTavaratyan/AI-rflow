"""
Test DAGs that simulate various failure scenarios for the AI agent.

Each DAG contains a task that fails in a specific, reproducible way:
  1. transient_error  — simulates a temporary connection timeout
  2. sql_syntax_error — executes malformed SQL
  3. oom_error        — simulates a memory exhaustion crash
  4. data_quality     — simulates a data quality check failure
  9. escalate_error   — ambiguous crash requiring human escalation
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator

from ai_rflow import on_task_failure

DEFAULT_ARGS = {
    "owner": "ai-agent-test",
    "retries": 0,
    "retry_delay": timedelta(minutes=1),
    "on_failure_callback": on_task_failure,
}


# ---------------------------------------------------------------------------
# 1. Transient connection error
# ---------------------------------------------------------------------------
def _simulate_transient_error():
    import socket
    raise ConnectionError(
        f"Could not connect to data-warehouse.internal:5439 — "
        f"Connection timed out after 30s (host={socket.gethostname()})"
    )


with DAG(
    dag_id="test_transient_error",
    default_args=DEFAULT_ARGS,
    description="Simulates a transient network/connection error",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent"],
) as dag_transient:

    PythonOperator(
        task_id="connect_to_warehouse",
        python_callable=_simulate_transient_error,
    )


# ---------------------------------------------------------------------------
# 2. SQL syntax error
# ---------------------------------------------------------------------------
def _simulate_sql_error():
    # Simulate what happens when a bad query is sent to a DB
    query = "SELEC * FROM users WHERE id = 1"
    raise Exception(
        f'(psycopg2.errors.SyntaxError) ERROR: syntax error at or near "SELEC"\n'
        f"LINE 1: {query}\n"
        f"         ^\n"
        f"[SQL: {query}]"
    )


with DAG(
    dag_id="test_sql_syntax_error",
    default_args=DEFAULT_ARGS,
    description="Simulates a SQL syntax error",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent"],
) as dag_sql:

    PythonOperator(
        task_id="run_query",
        python_callable=_simulate_sql_error,
    )


# ---------------------------------------------------------------------------
# 3. Out-of-memory (resource) error
# ---------------------------------------------------------------------------
def _simulate_oom():
    raise MemoryError(
        "Task killed by OOM killer: "
        "Attempted to allocate 8.2 GiB but only 512 MiB available. "
        "Consider increasing worker memory or optimizing the query."
    )


with DAG(
    dag_id="test_oom_error",
    default_args=DEFAULT_ARGS,
    description="Simulates an out-of-memory error",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent"],
) as dag_oom:

    PythonOperator(
        task_id="heavy_transform",
        python_callable=_simulate_oom,
    )


# ---------------------------------------------------------------------------
# 4. Data quality error
# ---------------------------------------------------------------------------
def _simulate_data_quality_error():
    total_rows = 10000
    null_count = 4500
    null_pct = null_count / total_rows * 100
    threshold = 5.0

    raise ValueError(
        f"Data quality check FAILED for table 'analytics.orders':\n"
        f"  Column 'customer_email' has {null_pct:.1f}% null values "
        f"({null_count}/{total_rows} rows)\n"
        f"  Threshold: {threshold}%\n"
        f"  This exceeds the acceptable null rate. "
        f"Possible causes: upstream ETL issue, schema migration, source system outage."
    )


with DAG(
    dag_id="test_data_quality_error",
    default_args=DEFAULT_ARGS,
    description="Simulates a data quality check failure",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent"],
) as dag_dq:

    PythonOperator(
        task_id="check_data_quality",
        python_callable=_simulate_data_quality_error,
    )


# ---------------------------------------------------------------------------
# 9. Ambiguous critical error — should trigger escalation
# ---------------------------------------------------------------------------
def _simulate_escalate_error():
    """Simulates an ambiguous, critical failure that the agent cannot
    confidently diagnose and should escalate to a human operator.

    The error mixes signals from multiple categories (data corruption,
    possible security issue, unknown internal state) so that the LLM
    has low confidence and chooses 'escalate'.
    """
    raise RuntimeError(
        "CRITICAL: Unexpected internal state in pipeline 'finance_daily'.\n"
        "  - Table 'payments' checksum mismatch: "
        "expected 0xa3f7c2, got 0x19b4e0 (possible data corruption).\n"
        "  - 347 rows modified outside scheduled ETL window "
        "(last known mutation: 2024-03-14 02:17 UTC).\n"
        "  - Audit log shows unrecognised service account 'svc-unknown-42'.\n"
        "  - Unable to determine root cause automatically. "
        "Manual investigation required."
    )


with DAG(
    dag_id="test_escalate_error",
    default_args=DEFAULT_ARGS,
    description="Ambiguous critical error — agent should escalate to human",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent"],
) as dag_escalate:

    PythonOperator(
        task_id="run_finance_pipeline",
        python_callable=_simulate_escalate_error,
    )
