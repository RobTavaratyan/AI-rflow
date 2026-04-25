"""
Observer Layer — receives failure events from Airflow DAGs via on_failure_callback.
"""

import logging
from ai_rflow.main import handle_failure

logger = logging.getLogger("ai_agent.observer")


def on_task_failure(context: dict) -> None:
    """Airflow on_failure_callback entry point.

    Called automatically when a task fails. Extracts key information
    from the Airflow context and delegates to the agent pipeline.
    """
    ti = context.get("task_instance")
    dag_run = context.get("dag_run")
    dag_id = ti.dag_id if ti else "unknown"
    task_id = ti.task_id if ti else "unknown"
    run_id = dag_run.run_id if dag_run else str(context.get("execution_date", ""))
    execution_date = str(context.get("execution_date", ""))
    exception = context.get("exception")

    logger.info("Task failure detected: dag=%s task=%s run_id=%s", dag_id, task_id, run_id)

    event = {
        "dag_id": dag_id,
        "task_id": task_id,
        "run_id": run_id,
        "execution_date": execution_date,
        "exception": str(exception) if exception else None,
        "try_number": (ti.try_number - 1) if ti else 1,
        "max_tries": ti.max_tries if ti else 0,
    }

    try:
        handle_failure(event)
    except Exception:
        logger.exception("Agent failed to handle event for %s.%s", dag_id, task_id)
