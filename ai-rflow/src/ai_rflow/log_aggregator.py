"""
Log Aggregator — fetches task logs from the Airflow REST API.
"""

import logging

import requests

from ai_rflow.config import get_env_or, get as cfg

logger = logging.getLogger("ai_agent.log_aggregator")


def fetch_task_log(dag_id: str, task_id: str, run_id: str,
                   try_number: int = 1) -> str:
    """Fetch the log for a specific task instance via Airflow REST API.

    Returns the last ``logging.max_log_lines`` lines of the log to keep the
    LLM context window manageable.
    """
    base_url = get_env_or("airflow", "base_url", "AIRFLOW_BASE_URL",
                          "http://localhost:8080")
    username = get_env_or("airflow", "username", "AIRFLOW_USERNAME", "airflow")
    password = get_env_or("airflow", "password", "AIRFLOW_PASSWORD", "airflow")
    max_lines = cfg("logging", "max_log_lines", 150)

    url = (
        f"{base_url}/api/v1/dags/{dag_id}/dagRuns/"
        f"{run_id}/taskInstances/{task_id}/logs/{try_number}"
    )

    try:
        resp = requests.get(
            url,
            auth=(username, password),
            headers={"Accept": "text/plain"},
            timeout=15,
        )
        resp.raise_for_status()
        log_text = resp.text
    except requests.RequestException as exc:
        logger.warning("Could not fetch log from Airflow API: %s", exc)
        return f"[Log unavailable: {exc}]"

    lines = log_text.strip().splitlines()
    if len(lines) > max_lines:
        lines = lines[-max_lines:]
    return "\n".join(lines)
