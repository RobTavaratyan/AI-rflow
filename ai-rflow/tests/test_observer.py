"""Tests for the observer module — Airflow on_failure_callback entry point."""

from unittest.mock import MagicMock, patch

from ai_rflow.observer import on_task_failure


def _make_context(dag_id="test_dag", task_id="test_task",
                  run_id="manual__2024-01-01", try_number=2,
                  max_tries=3, exception=None):
    ti = MagicMock()
    ti.dag_id = dag_id
    ti.task_id = task_id
    ti.try_number = try_number
    ti.max_tries = max_tries

    dag_run = MagicMock()
    dag_run.run_id = run_id

    return {
        "task_instance": ti,
        "dag_run": dag_run,
        "execution_date": "2024-01-01T00:00:00",
        "exception": exception,
    }


class TestOnTaskFailure:
    @patch("ai_rflow.observer.handle_failure")
    def test_calls_handle_failure(self, mock_handle):
        ctx = _make_context()
        on_task_failure(ctx)
        mock_handle.assert_called_once()

    @patch("ai_rflow.observer.handle_failure")
    def test_extracts_dag_id(self, mock_handle):
        ctx = _make_context(dag_id="my_dag")
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["dag_id"] == "my_dag"

    @patch("ai_rflow.observer.handle_failure")
    def test_extracts_task_id(self, mock_handle):
        ctx = _make_context(task_id="my_task")
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["task_id"] == "my_task"

    @patch("ai_rflow.observer.handle_failure")
    def test_extracts_run_id(self, mock_handle):
        ctx = _make_context(run_id="manual__2024-03-21T10:00:00+00:00")
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["run_id"] == "manual__2024-03-21T10:00:00+00:00"

    @patch("ai_rflow.observer.handle_failure")
    def test_decrements_try_number(self, mock_handle):
        """Airflow increments try_number before callback, so we subtract 1."""
        ctx = _make_context(try_number=3)
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["try_number"] == 2

    @patch("ai_rflow.observer.handle_failure")
    def test_extracts_max_tries(self, mock_handle):
        ctx = _make_context(max_tries=5)
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["max_tries"] == 5

    @patch("ai_rflow.observer.handle_failure")
    def test_extracts_exception_as_string(self, mock_handle):
        exc = ConnectionError("timeout")
        ctx = _make_context(exception=exc)
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["exception"] == "timeout"

    @patch("ai_rflow.observer.handle_failure")
    def test_none_exception(self, mock_handle):
        ctx = _make_context(exception=None)
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["exception"] is None

    @patch("ai_rflow.observer.handle_failure")
    def test_missing_task_instance(self, mock_handle):
        ctx = {
            "task_instance": None,
            "dag_run": MagicMock(run_id="run_1"),
            "execution_date": "2024-01-01",
            "exception": None,
        }
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["dag_id"] == "unknown"
        assert event["task_id"] == "unknown"
        assert event["try_number"] == 1
        assert event["max_tries"] == 0

    @patch("ai_rflow.observer.handle_failure")
    def test_missing_dag_run_uses_execution_date(self, mock_handle):
        ti = MagicMock()
        ti.dag_id = "d"
        ti.task_id = "t"
        ti.try_number = 1
        ti.max_tries = 0
        ctx = {
            "task_instance": ti,
            "dag_run": None,
            "execution_date": "2024-01-01T00:00:00",
            "exception": None,
        }
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["run_id"] == "2024-01-01T00:00:00"

    @patch("ai_rflow.observer.handle_failure")
    def test_agent_exception_is_caught(self, mock_handle):
        """Observer must not propagate exceptions back to Airflow."""
        mock_handle.side_effect = RuntimeError("Agent crashed")
        ctx = _make_context()
        # Should not raise
        on_task_failure(ctx)

    @patch("ai_rflow.observer.handle_failure")
    def test_execution_date_in_event(self, mock_handle):
        ctx = _make_context()
        on_task_failure(ctx)
        event = mock_handle.call_args.args[0]
        assert event["execution_date"] == "2024-01-01T00:00:00"
