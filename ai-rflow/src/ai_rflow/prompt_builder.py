"""
Prompt Builder — constructs prompts for the LLM from failure events and logs.
"""
from __future__ import annotations

from ai_rflow.config import get as cfg

SYSTEM_PROMPT = """\
You are an expert Apache Airflow operations engineer. Your job is to analyze
task failure logs and provide structured diagnostics.

For every failure you MUST respond with a valid JSON object containing exactly
these fields:

{
  "error_category": "<one of: transient_error | syntax_error | resource_error | data_quality_error | configuration_error | dependency_error | unknown>",
  "root_cause": "<1-2 sentence description of the root cause>",
  "confidence": <float 0.0–1.0>,
  "recommended_action": "<one of: retry | notify | fix_and_retry | escalate>",
  "explanation": "<brief explanation for the on-call engineer>",
  "suggested_fix": "<a JSON object with 'find' and 'replace' keys if you can fix the code, otherwise null>"
}

Rules:
- "retry" — for transient/intermittent errors (network timeouts, temp unavailability)
- "notify" — when the issue needs human attention but is not auto-fixable
- "fix_and_retry" — when you can suggest a concrete code fix. You MUST provide
  suggested_fix as {"find": "<exact string in the source code>", "replace": "<corrected string>"}
  The "find" value must be an EXACT substring of the DAG source code provided.
- "escalate" — when the issue is critical or you are unsure (confidence < 0.4)
- Always set confidence honestly. If you are guessing, say so.
- Do NOT invent information. If the log is insufficient, say so in root_cause.
- When suggesting a fix, make the MINIMAL change needed. Do not rewrite entire functions.
"""


def build_prompt(event: dict, log_text: str,
                 dag_source: str | None = None) -> list[dict]:
    """Build a list of messages (system + user) for the Claude API call."""
    source_section = ""
    if dag_source:
        source_section = (
            f"\n## DAG Source Code\n```python\n{dag_source}\n```\n\n"
        )

    user_content = (
        f"## Task Failure Event\n"
        f"- **DAG**: `{event['dag_id']}`\n"
        f"- **Task**: `{event['task_id']}`\n"
        f"- **Execution Date**: `{event['execution_date']}`\n"
        f"- **Try Number**: {event.get('try_number', '?')} / "
        f"{event.get('max_tries', '?')}\n"
        f"- **Exception**: `{event.get('exception', 'N/A')}`\n\n"
        f"## Task Log (last lines)\n```\n{log_text}\n```\n"
        f"{source_section}"
        f"Analyze this failure and respond with the JSON object as specified."
    )

    return [
        {"role": "user", "content": user_content},
    ]


def get_system_prompt() -> str:
    """Return the system prompt, allowing a YAML override at ``llm.system_prompt``."""
    override = cfg("llm", "system_prompt", None)
    if override:
        return override
    return SYSTEM_PROMPT
