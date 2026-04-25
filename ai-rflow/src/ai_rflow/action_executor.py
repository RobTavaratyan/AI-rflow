"""
Action Executor — carries out the recommended action (retry, notify, escalate, fix).
"""

import json
import logging

import requests

from ai_rflow.code_fixer import apply_fix
from ai_rflow.config import get_env_or, get as cfg

logger = logging.getLogger("ai_agent.action_executor")


def _airflow_conn() -> tuple[str, str, str]:
    base_url = get_env_or("airflow", "base_url", "AIRFLOW_BASE_URL",
                          "http://localhost:8080")
    username = get_env_or("airflow", "username", "AIRFLOW_USERNAME", "airflow")
    password = get_env_or("airflow", "password", "AIRFLOW_PASSWORD", "airflow")
    return base_url, username, password


def _slack_conn() -> tuple[str, str]:
    token = get_env_or("slack", "bot_token", "SLACK_BOT_TOKEN", "")
    channel = get_env_or("slack", "channel", "SLACK_CHANNEL", "#airflow-alerts")
    return token, channel


def _auto_actions() -> set[str]:
    return set(cfg("actions", "auto", ["retry", "notify", "fix_and_retry"]) or [])


def _human_actions() -> set[str]:
    return set(cfg("actions", "human_required", ["escalate"]) or [])


def execute(event: dict, diagnosis: dict) -> dict:
    """Execute the recommended action and return an execution report."""
    action = diagnosis.get("recommended_action", "escalate")
    auto = _auto_actions()
    human = _human_actions()

    if action not in auto and action not in human:
        logger.warning(
            "Action %r is not in configured auto/human lists — falling back to notify",
            action,
        )
        report = _notify_slack(event, diagnosis, prefix="UNCONFIGURED ACTION")
        report["action_taken"] = "notify"
        report["details"] = (
            f"Unknown or disabled action: {action}. " + report.get("details", "")
        )
        return report

    if action == "retry":
        report = _retry_task(event, diagnosis)
        _notify_slack(event, diagnosis, prefix="AUTO-RETRY")
    elif action == "notify":
        report = _notify_slack(event, diagnosis)
    elif action == "fix_and_retry":
        report = _fix_and_retry(event, diagnosis)
    elif action == "escalate":
        report = _notify_slack(event, diagnosis, needs_approval=True)
        report["action_taken"] = "escalate"
        report["details"] += " (awaiting human approval)"
    else:
        # Configured but not implemented — treat as notify.
        report = _notify_slack(event, diagnosis, prefix=action.upper())
        report["action_taken"] = action

    logger.info("Action result: %s", report)
    return report


def _fix_and_retry(event: dict, diagnosis: dict) -> dict:
    """Apply a code fix suggested by the LLM, then retry the task."""
    dag_id = event["dag_id"]
    suggested_fix = diagnosis.get("suggested_fix")

    if not suggested_fix:
        _notify_slack(event, diagnosis, prefix="FIX FAILED")
        return {"action_taken": "fix_and_retry", "success": False,
                "details": "No suggested_fix provided by LLM"}

    # Convert suggested_fix to string if it's a dict
    fix_str = suggested_fix if isinstance(suggested_fix, str) else json.dumps(suggested_fix)

    # Apply the fix to the DAG source file
    fix_report = apply_fix(dag_id, fix_str)

    if not fix_report["success"]:
        _notify_slack(event, diagnosis, prefix="FIX FAILED")
        return {"action_taken": "fix_and_retry", "success": False,
                "details": f"Fix failed: {fix_report['details']}"}

    logger.info("Code fix applied: %s", fix_report["details"])

    # Retry the task after applying the fix
    retry_report = _retry_task(event, diagnosis)

    _notify_slack(event, diagnosis, prefix="AUTO-FIX APPLIED")

    return {
        "action_taken": "fix_and_retry",
        "success": retry_report["success"],
        "details": f"Fix: {fix_report['details']}; Retry: {retry_report['details']}",
        "backup": fix_report.get("backup"),
    }


def _retry_task(event: dict, diagnosis: dict) -> dict:
    """Clear a failed task instance so that Airflow reschedules it."""
    dag_id = event["dag_id"]
    run_id = event.get("run_id", event["execution_date"])
    task_id = event["task_id"]

    base_url, username, password = _airflow_conn()
    url = f"{base_url}/api/v1/dags/{dag_id}/clearTaskInstances"

    try:
        resp = requests.post(
            url,
            auth=(username, password),
            headers={"Content-Type": "application/json"},
            json={
                "dry_run": False,
                "dag_run_id": run_id,
                "task_ids": [task_id],
                "only_failed": True,
            },
            timeout=10,
        )
        resp.raise_for_status()
        return {"action_taken": "retry", "success": True,
                "details": f"Task {dag_id}.{task_id} cleared for retry"}
    except requests.RequestException as exc:
        logger.error("Retry failed: %s", exc)
        return {"action_taken": "retry", "success": False,
                "details": str(exc)}


def _notify_slack(event: dict, diagnosis: dict, *,
                  prefix: str = "ALERT",
                  needs_approval: bool = False) -> dict:
    """Send a Slack notification via Bot Token API (chat.postMessage)."""
    token, channel = _slack_conn()
    if not token:
        logger.warning("Slack bot token not set — skipping notification")
        return {"action_taken": "notify", "success": False,
                "details": "Slack bot token not configured"}

    emoji = ":rotating_light:" if needs_approval else ":warning:"
    approval_note = (
        "\n:hand: *Human approval required* — please review and act."
        if needs_approval else ""
    )

    fix_info = diagnosis.get("suggested_fix")
    fix_display = "N/A"
    if fix_info:
        if isinstance(fix_info, dict):
            find = fix_info.get("find", "")[:80]
            replace = fix_info.get("replace", "")[:80]
            fix_display = f"`{find}` → `{replace}`"
        else:
            fix_display = str(fix_info)[:160]

    meta = diagnosis.get("_meta", {})
    text = (
        f"{emoji} *[{prefix}] Airflow Task Failure*\n"
        f">*DAG:* `{event['dag_id']}` | *Task:* `{event['task_id']}`\n"
        f">*Category:* `{diagnosis.get('error_category', '?')}`\n"
        f">*Root Cause:* {diagnosis.get('root_cause', '?')}\n"
        f">*Confidence:* {diagnosis.get('confidence', '?')}\n"
        f">*Action:* `{diagnosis.get('recommended_action', '?')}`\n"
        f">*Explanation:* {diagnosis.get('explanation', '?')}\n"
        f">*Suggested Fix:* {fix_display}\n"
        f">*Model:* {meta.get('model', '?')} | "
        f"Tokens: {meta.get('input_tokens', '?')}→{meta.get('output_tokens', '?')} | "
        f"Latency: {meta.get('latency_s', '?')}s"
        f"{approval_note}"
    )

    try:
        resp = requests.post(
            "https://slack.com/api/chat.postMessage",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={"channel": channel, "text": text},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        if not data.get("ok"):
            error = data.get("error", "unknown")
            logger.error("Slack API error: %s", error)
            return {"action_taken": "notify", "success": False,
                    "details": f"Slack API error: {error}"}
        return {"action_taken": "notify", "success": True,
                "details": "Slack notification sent"}
    except requests.RequestException as exc:
        logger.error("Slack notification failed: %s", exc)
        return {"action_taken": "notify", "success": False,
                "details": str(exc)}
