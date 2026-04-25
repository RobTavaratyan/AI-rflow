"""
Agent Main — orchestrates the full failure-handling pipeline.

Pipeline: Event → Log Aggregation → DAG Source Reading → Sanitization →
          Prompt Building → LLM Analysis → Action Execution
"""

import json
import logging
import time

from ai_rflow.log_aggregator import fetch_task_log
from ai_rflow.sanitizer import sanitize
from ai_rflow.prompt_builder import build_prompt, get_system_prompt
from ai_rflow.llm_client import analyze_failure
from ai_rflow.action_executor import execute
from ai_rflow.code_fixer import read_dag_source

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("ai_agent.main")


def handle_failure(event: dict) -> dict:
    """End-to-end failure handling pipeline.

    Args:
        event: dict with dag_id, task_id, run_id, execution_date,
               exception, try_number, max_tries.

    Returns:
        A report dict with diagnosis and action results.
    """
    t0 = time.time()
    dag_id = event["dag_id"]
    task_id = event["task_id"]

    logger.info("=== Agent pipeline started for %s.%s ===", dag_id, task_id)

    # 1. Fetch logs
    logger.info("Step 1: Fetching task logs...")
    log_text = fetch_task_log(
        dag_id=dag_id,
        task_id=task_id,
        run_id=event.get("run_id", event["execution_date"]),
        try_number=event.get("try_number", 1),
    )

    # 2. Read DAG source code (for fix_and_retry capability)
    logger.info("Step 2: Reading DAG source code...")
    dag_source = read_dag_source(dag_id)
    if dag_source:
        logger.info("DAG source loaded (%d chars)", len(dag_source))
    else:
        logger.warning("Could not read DAG source for %s", dag_id)

    # 3. Sanitize
    logger.info("Step 3: Sanitizing logs...")
    sanitized_log = sanitize(log_text)
    sanitized_source = sanitize(dag_source) if dag_source else None

    # 4. Build prompt
    logger.info("Step 4: Building LLM prompt...")
    messages = build_prompt(event, sanitized_log, dag_source=sanitized_source)
    system_prompt = get_system_prompt()

    # 5. Call LLM
    logger.info("Step 5: Calling Claude API...")
    diagnosis = analyze_failure(system_prompt, messages)
    logger.info(
        "Diagnosis: category=%s confidence=%.2f action=%s",
        diagnosis.get("error_category"),
        diagnosis.get("confidence", 0),
        diagnosis.get("recommended_action"),
    )

    # 6. Execute action
    logger.info("Step 6: Executing recommended action...")
    action_report = execute(event, diagnosis)

    total_time = time.time() - t0
    report = {
        "event": event,
        "diagnosis": diagnosis,
        "action_report": action_report,
        "total_time_s": round(total_time, 2),
    }

    logger.info(
        "=== Agent pipeline completed in %.2fs for %s.%s ===",
        total_time, dag_id, task_id,
    )

    return report
