"""Tests for the prompt_builder module — covers prompt structure and content."""

import pytest
from ai_rflow.prompt_builder import build_prompt, get_system_prompt


SAMPLE_EVENT = {
    "dag_id": "test_dag",
    "task_id": "test_task",
    "execution_date": "2024-01-01T00:00:00",
    "try_number": 1,
    "max_tries": 3,
    "exception": "ConnectionError: timeout",
}


# ── System prompt ─────────────────────────────────────────────────────────

class TestSystemPrompt:
    def test_contains_required_json_fields(self):
        prompt = get_system_prompt()
        for field in ["error_category", "root_cause", "confidence",
                      "recommended_action", "explanation", "suggested_fix"]:
            assert field in prompt

    def test_contains_all_error_categories(self):
        prompt = get_system_prompt()
        for cat in ["transient_error", "syntax_error", "resource_error",
                     "data_quality_error", "configuration_error",
                     "dependency_error", "unknown"]:
            assert cat in prompt

    def test_contains_all_actions(self):
        prompt = get_system_prompt()
        for action in ["retry", "notify", "fix_and_retry", "escalate"]:
            assert action in prompt

    def test_mentions_find_replace_format(self):
        prompt = get_system_prompt()
        assert "find" in prompt
        assert "replace" in prompt

    def test_mentions_confidence_threshold(self):
        prompt = get_system_prompt()
        assert "0.4" in prompt

    def test_is_nonempty_string(self):
        prompt = get_system_prompt()
        assert isinstance(prompt, str)
        assert len(prompt) > 100


# ── build_prompt without DAG source ───────────────────────────────────────

class TestBuildPromptBasic:
    def test_returns_single_user_message(self):
        messages = build_prompt(SAMPLE_EVENT, "ERROR: fail")
        assert len(messages) == 1
        assert messages[0]["role"] == "user"

    def test_contains_dag_id(self):
        messages = build_prompt(SAMPLE_EVENT, "log text")
        assert "test_dag" in messages[0]["content"]

    def test_contains_task_id(self):
        messages = build_prompt(SAMPLE_EVENT, "log text")
        assert "test_task" in messages[0]["content"]

    def test_contains_execution_date(self):
        messages = build_prompt(SAMPLE_EVENT, "log text")
        assert "2024-01-01T00:00:00" in messages[0]["content"]

    def test_contains_exception(self):
        messages = build_prompt(SAMPLE_EVENT, "log text")
        assert "ConnectionError: timeout" in messages[0]["content"]

    def test_contains_log_text(self):
        messages = build_prompt(SAMPLE_EVENT, "ERROR: connection refused")
        assert "connection refused" in messages[0]["content"]

    def test_contains_try_number(self):
        messages = build_prompt(SAMPLE_EVENT, "log")
        assert "1" in messages[0]["content"]
        assert "3" in messages[0]["content"]

    def test_contains_analysis_instruction(self):
        messages = build_prompt(SAMPLE_EVENT, "log")
        assert "Analyze this failure" in messages[0]["content"]

    def test_no_dag_source_section_without_source(self):
        messages = build_prompt(SAMPLE_EVENT, "log", dag_source=None)
        assert "DAG Source Code" not in messages[0]["content"]

    def test_missing_optional_fields_use_defaults(self):
        minimal_event = {
            "dag_id": "my_dag",
            "task_id": "my_task",
            "execution_date": "2024-01-01",
        }
        messages = build_prompt(minimal_event, "log")
        content = messages[0]["content"]
        assert "?" in content  # try_number and max_tries default to '?'
        assert "N/A" in content  # exception defaults to 'N/A'


# ── build_prompt with DAG source ──────────────────────────────────────────

class TestBuildPromptWithSource:
    def test_includes_dag_source_section(self):
        source = 'dag_id="test_dag"\nprint("hello")'
        messages = build_prompt(SAMPLE_EVENT, "log", dag_source=source)
        content = messages[0]["content"]
        assert "DAG Source Code" in content
        assert "```python" in content
        assert 'print("hello")' in content

    def test_dag_source_none_no_section(self):
        messages = build_prompt(SAMPLE_EVENT, "log", dag_source=None)
        assert "DAG Source Code" not in messages[0]["content"]

    def test_dag_source_empty_string_no_section(self):
        messages = build_prompt(SAMPLE_EVENT, "log", dag_source="")
        assert "DAG Source Code" not in messages[0]["content"]

    def test_multiline_source_preserved(self):
        source = "import os\n\ndef task():\n    pass"
        messages = build_prompt(SAMPLE_EVENT, "log", dag_source=source)
        assert "import os" in messages[0]["content"]
        assert "def task():" in messages[0]["content"]
