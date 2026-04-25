"""Tests for the main orchestrator — end-to-end pipeline (all externals mocked)."""

from unittest.mock import patch, MagicMock

import pytest

from ai_rflow.main import handle_failure


SAMPLE_EVENT = {
    "dag_id": "test_dag",
    "task_id": "test_task",
    "run_id": "manual__2024-01-01T00:00:00",
    "execution_date": "2024-01-01T00:00:00",
    "exception": "ConnectionError: timeout",
    "try_number": 1,
    "max_tries": 3,
}


def _mock_diagnosis(action="retry", category="transient_error"):
    return {
        "error_category": category,
        "root_cause": "test",
        "confidence": 0.9,
        "recommended_action": action,
        "explanation": "test",
        "suggested_fix": None,
        "_meta": {"model": "test", "input_tokens": 100,
                  "output_tokens": 50, "latency_s": 0.5},
    }


class TestHandleFailure:
    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_returns_report_with_all_keys(self, mock_log, mock_source,
                                          mock_llm, mock_exec):
        mock_log.return_value = "ERROR: connection refused"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "cleared"}

        report = handle_failure(SAMPLE_EVENT)

        assert "event" in report
        assert "diagnosis" in report
        assert "action_report" in report
        assert "total_time_s" in report

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_fetches_log_with_correct_params(self, mock_log, mock_source,
                                              mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        handle_failure(SAMPLE_EVENT)

        mock_log.assert_called_once_with(
            dag_id="test_dag",
            task_id="test_task",
            run_id="manual__2024-01-01T00:00:00",
            try_number=1,
        )

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_reads_dag_source(self, mock_log, mock_source, mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = 'dag_id="test_dag"\nprint("hello")'
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        handle_failure(SAMPLE_EVENT)

        mock_source.assert_called_once_with("test_dag")

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_sanitizes_log_before_prompt(self, mock_log, mock_source,
                                         mock_llm, mock_exec):
        mock_log.return_value = "Error from user@example.com at 10.0.0.1"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        handle_failure(SAMPLE_EVENT)

        # The messages passed to LLM should be sanitized
        call_args = mock_llm.call_args
        messages = call_args.args[1]
        content = messages[0]["content"]
        assert "user@example.com" not in content
        assert "[EMAIL]" in content

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_sanitizes_dag_source(self, mock_log, mock_source,
                                   mock_llm, mock_exec):
        mock_log.return_value = "error log"
        mock_source.return_value = 'password=secret123\ndag_id="test_dag"'
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        handle_failure(SAMPLE_EVENT)

        call_args = mock_llm.call_args
        messages = call_args.args[1]
        content = messages[0]["content"]
        assert "secret123" not in content
        assert "[REDACTED]" in content

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_no_source_skips_source_section(self, mock_log, mock_source,
                                             mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        handle_failure(SAMPLE_EVENT)

        messages = mock_llm.call_args.args[1]
        assert "DAG Source Code" not in messages[0]["content"]

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_passes_system_prompt_to_llm(self, mock_log, mock_source,
                                          mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        handle_failure(SAMPLE_EVENT)

        system_prompt = mock_llm.call_args.args[0]
        assert "error_category" in system_prompt

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_executes_recommended_action(self, mock_log, mock_source,
                                          mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis(action="notify",
                                                 category="data_quality_error")
        mock_exec.return_value = {"action_taken": "notify", "success": True,
                                  "details": "sent"}

        report = handle_failure(SAMPLE_EVENT)

        mock_exec.assert_called_once()
        assert report["action_report"]["action_taken"] == "notify"

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_report_contains_event(self, mock_log, mock_source,
                                    mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        report = handle_failure(SAMPLE_EVENT)

        assert report["event"]["dag_id"] == "test_dag"
        assert report["event"]["task_id"] == "test_task"

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_report_contains_timing(self, mock_log, mock_source,
                                     mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        report = handle_failure(SAMPLE_EVENT)

        assert isinstance(report["total_time_s"], float)
        assert report["total_time_s"] >= 0

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_falls_back_to_execution_date_for_run_id(self, mock_log,
                                                      mock_source,
                                                      mock_llm, mock_exec):
        mock_log.return_value = "log"
        mock_source.return_value = None
        mock_llm.return_value = _mock_diagnosis()
        mock_exec.return_value = {"action_taken": "retry", "success": True,
                                  "details": "ok"}

        event = {
            "dag_id": "d", "task_id": "t",
            "execution_date": "2024-01-01",
            "try_number": 1, "max_tries": 0,
        }
        handle_failure(event)

        mock_log.assert_called_once_with(
            dag_id="d", task_id="t",
            run_id="2024-01-01", try_number=1,
        )

    @patch("ai_rflow.main.execute")
    @patch("ai_rflow.main.analyze_failure")
    @patch("ai_rflow.main.read_dag_source")
    @patch("ai_rflow.main.fetch_task_log")
    def test_pipeline_order(self, mock_log, mock_source, mock_llm, mock_exec):
        """Verify the pipeline executes steps in correct order."""
        call_order = []
        mock_log.side_effect = lambda **kw: (call_order.append("log"), "log")[1]
        mock_source.side_effect = lambda x: (call_order.append("source"), None)[1]
        mock_llm.side_effect = lambda s, m: (call_order.append("llm"),
                                              _mock_diagnosis())[1]
        mock_exec.side_effect = lambda e, d: (call_order.append("exec"),
                                               {"action_taken": "retry",
                                                "success": True, "details": "ok"})[1]

        handle_failure(SAMPLE_EVENT)

        assert call_order == ["log", "source", "llm", "exec"]
