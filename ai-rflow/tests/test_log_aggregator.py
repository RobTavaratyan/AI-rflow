"""Tests for the log_aggregator module — fetches task logs from Airflow API."""

from unittest.mock import patch, MagicMock

import pytest

from ai_rflow.log_aggregator import fetch_task_log


class TestFetchTaskLog:
    @patch("ai_rflow.log_aggregator.requests.get")
    def test_returns_log_text(self, mock_get):
        mock_get.return_value = MagicMock(
            status_code=200,
            text="Line 1\nLine 2\nLine 3\n",
            raise_for_status=MagicMock(),
        )
        result = fetch_task_log("dag1", "task1", "run1", try_number=1)
        assert "Line 1" in result
        assert "Line 3" in result

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_constructs_correct_url(self, mock_get):
        mock_get.return_value = MagicMock(
            text="log", raise_for_status=MagicMock()
        )
        fetch_task_log("my_dag", "my_task", "manual__2024-01-01", try_number=2)
        url = mock_get.call_args.args[0]
        assert "dags/my_dag/dagRuns/manual__2024-01-01" in url
        assert "taskInstances/my_task/logs/2" in url

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_uses_basic_auth(self, mock_get):
        mock_get.return_value = MagicMock(
            text="log", raise_for_status=MagicMock()
        )
        fetch_task_log("d", "t", "r")
        auth = mock_get.call_args.kwargs["auth"]
        assert auth == ("airflow", "airflow")

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_requests_plain_text(self, mock_get):
        mock_get.return_value = MagicMock(
            text="log", raise_for_status=MagicMock()
        )
        fetch_task_log("d", "t", "r")
        headers = mock_get.call_args.kwargs["headers"]
        assert headers["Accept"] == "text/plain"

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_truncates_long_logs(self, mock_get):
        long_log = "\n".join([f"Line {i}" for i in range(500)])
        mock_get.return_value = MagicMock(
            text=long_log, raise_for_status=MagicMock()
        )
        result = fetch_task_log("d", "t", "r")
        lines = result.strip().splitlines()
        assert len(lines) == 150
        assert "Line 499" in result  # should keep last lines
        assert "Line 0" not in result  # should drop first lines

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_short_log_not_truncated(self, mock_get):
        short_log = "Line 1\nLine 2\nLine 3"
        mock_get.return_value = MagicMock(
            text=short_log, raise_for_status=MagicMock()
        )
        result = fetch_task_log("d", "t", "r")
        assert result.strip().splitlines() == ["Line 1", "Line 2", "Line 3"]

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_api_error_returns_unavailable_message(self, mock_get):
        from requests.exceptions import ConnectionError
        mock_get.side_effect = ConnectionError("Connection refused")
        result = fetch_task_log("d", "t", "r")
        assert "[Log unavailable:" in result
        assert "Connection refused" in result

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_http_404_returns_unavailable(self, mock_get):
        from requests.exceptions import HTTPError
        mock_get.side_effect = HTTPError("404 Not Found")
        result = fetch_task_log("d", "t", "r")
        assert "[Log unavailable:" in result

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_timeout_returns_unavailable(self, mock_get):
        from requests.exceptions import Timeout
        mock_get.side_effect = Timeout("Request timed out")
        result = fetch_task_log("d", "t", "r")
        assert "[Log unavailable:" in result

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_empty_log_returns_empty(self, mock_get):
        mock_get.return_value = MagicMock(
            text="", raise_for_status=MagicMock()
        )
        result = fetch_task_log("d", "t", "r")
        assert result == ""

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_default_try_number_is_1(self, mock_get):
        mock_get.return_value = MagicMock(
            text="log", raise_for_status=MagicMock()
        )
        fetch_task_log("d", "t", "r")
        url = mock_get.call_args.args[0]
        assert url.endswith("/logs/1")

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_respects_runtime_max_log_lines_override(self, mock_get):
        """Changing logging.max_log_lines in config takes effect on next call."""
        import ai_rflow.config as config_module
        cfg = config_module._config or {}
        cfg.setdefault("logging", {})["max_log_lines"] = 10
        config_module._config = cfg

        long_log = "\n".join([f"Line {i}" for i in range(500)])
        mock_get.return_value = MagicMock(
            text=long_log, raise_for_status=MagicMock()
        )
        result = fetch_task_log("d", "t", "r")
        assert len(result.splitlines()) == 10

    @patch("ai_rflow.log_aggregator.requests.get")
    def test_uses_configured_airflow_conn(self, mock_get):
        """Airflow connection details come from YAML config."""
        import ai_rflow.config as config_module
        cfg = config_module._config or {}
        cfg.setdefault("airflow", {}).update({
            "base_url": "https://airflow.example.com",
            "username": "alice",
            "password": "secret",
        })
        config_module._config = cfg

        mock_get.return_value = MagicMock(
            text="log", raise_for_status=MagicMock()
        )
        fetch_task_log("d", "t", "r")
        url = mock_get.call_args.args[0]
        assert url.startswith("https://airflow.example.com/")
        assert mock_get.call_args.kwargs["auth"] == ("alice", "secret")
