"""
Advanced test DAGs with fixable errors and multi-step pipelines.

These DAGs demonstrate the AI agent's ability to:
  5. Fix a wrong column name in SQL and retry
  6. Fix a wrong table name in a query and retry
  7. Handle a multi-step ETL pipeline where one stage fails
  8. Fix a misconfigured date format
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
# 5. Fixable SQL error — wrong column name
# ---------------------------------------------------------------------------
def _run_query_wrong_column():
    """Simulates a query with a wrong column name.
    The correct column is 'email' but the query uses 'emial' (typo).
    Available columns: id, name, email, created_at, status
    """
    import sqlite3
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE users (id INTEGER, name TEXT, email TEXT, "
        "created_at TEXT, status TEXT)"
    )
    db.execute(
        "INSERT INTO users VALUES (1, 'Alice', 'alice@example.com', "
        "'2024-01-01', 'active')"
    )
    # BUG: 'emial' should be 'email'
    result = db.execute("SELECT id, name, emial FROM users WHERE status = 'active'")
    rows = result.fetchall()
    return rows


with DAG(
    dag_id="test_fixable_column_error",
    default_args=DEFAULT_ARGS,
    description="SQL with wrong column name — agent should fix it",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent", "auto-fix"],
) as dag_col:

    PythonOperator(
        task_id="query_users",
        python_callable=_run_query_wrong_column,
    )


# ---------------------------------------------------------------------------
# 6. Fixable SQL error — wrong table name
# ---------------------------------------------------------------------------
def _run_query_wrong_table():
    """Simulates a query referencing a wrong table name.
    The correct table is 'orders' but the query uses 'ordrs' (typo).
    Available tables: users, orders, products, payments
    """
    import sqlite3
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE orders (id INTEGER, user_id INTEGER, amount REAL, "
        "order_date TEXT, status TEXT)"
    )
    db.execute(
        "INSERT INTO orders VALUES (1, 1, 99.99, '2024-03-15', 'completed')"
    )
    # BUG: 'ordrs' should be 'orders'
    result = db.execute("SELECT * FROM ordrs WHERE status = 'completed'")
    rows = result.fetchall()
    return rows


with DAG(
    dag_id="test_fixable_table_error",
    default_args=DEFAULT_ARGS,
    description="SQL with wrong table name — agent should fix it",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent", "auto-fix"],
) as dag_tbl:

    PythonOperator(
        task_id="query_orders",
        python_callable=_run_query_wrong_table,
    )


# ---------------------------------------------------------------------------
# 7. Multi-step ETL pipeline (extract → validate → transform → load)
# ---------------------------------------------------------------------------
def _extract_data(**kwargs):
    """Step 1: Extract data from source."""
    data = [
        {"id": 1, "name": "Alice", "amount": 150.0, "date": "2024-03-15"},
        {"id": 2, "name": "Bob", "amount": -50.0, "date": "2024-03-16"},
        {"id": 3, "name": "Charlie", "amount": 200.0, "date": "2024-03-17"},
    ]
    kwargs["ti"].xcom_push(key="raw_data", value=data)
    print(f"Extracted {len(data)} records")


def _validate_data(**kwargs):
    """Step 2: Validate data quality."""
    data = kwargs["ti"].xcom_pull(key="raw_data", task_ids="extract")
    errors = []
    for row in data:
        if row["amount"] < 0:
            errors.append(
                f"Row id={row['id']}: negative amount {row['amount']}"
            )
    if errors:
        raise ValueError(
            f"Data validation failed with {len(errors)} error(s):\n"
            + "\n".join(f"  - {e}" for e in errors)
        )
    kwargs["ti"].xcom_push(key="validated_data", value=data)


def _transform_data(**kwargs):
    """Step 3: Transform data."""
    data = kwargs["ti"].xcom_pull(key="validated_data", task_ids="validate")
    for row in data:
        row["amount_usd"] = round(row["amount"] * 1.0, 2)
        row["processed_at"] = datetime.now().isoformat()
    kwargs["ti"].xcom_push(key="transformed_data", value=data)
    print(f"Transformed {len(data)} records")


def _load_data(**kwargs):
    """Step 4: Load data to destination."""
    data = kwargs["ti"].xcom_pull(
        key="transformed_data", task_ids="transform"
    )
    print(f"Loaded {len(data)} records to destination")


with DAG(
    dag_id="test_etl_pipeline",
    default_args=DEFAULT_ARGS,
    description="Multi-step ETL pipeline — validation step fails on bad data",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent", "pipeline"],
) as dag_etl:

    extract = PythonOperator(
        task_id="extract", python_callable=_extract_data,
    )
    validate = PythonOperator(
        task_id="validate", python_callable=_validate_data,
    )
    transform = PythonOperator(
        task_id="transform", python_callable=_transform_data,
    )
    load = PythonOperator(
        task_id="load", python_callable=_load_data,
    )

    extract >> validate >> transform >> load


# ---------------------------------------------------------------------------
# 8. Fixable date format error
# ---------------------------------------------------------------------------
def _process_with_wrong_date_format():
    """Simulates a date parsing error due to wrong format string.
    The input dates are in 'YYYY-MM-DD' format but the code uses
    '%d/%m/%Y' format (wrong).
    """
    from datetime import datetime as dt

    raw_dates = ["2024-03-15", "2024-03-16", "2024-03-17"]
    parsed = []
    for d in raw_dates:
        # BUG: format should be '%Y-%m-%d' not '%d/%m/%Y'
        parsed.append(dt.strptime(d, "%d/%m/%Y"))
    return parsed


with DAG(
    dag_id="test_fixable_date_format",
    default_args=DEFAULT_ARGS,
    description="Date parsing with wrong format — agent should fix it",
    schedule=None,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["test", "ai-agent", "auto-fix"],
) as dag_date:

    PythonOperator(
        task_id="parse_dates",
        python_callable=_process_with_wrong_date_format,
    )
