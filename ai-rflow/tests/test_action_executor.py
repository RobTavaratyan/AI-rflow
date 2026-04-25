"""Tests for the action_executor module — covers all action paths."""

import json
from unittest.mock import patch, MagicMock

import pytest

import ai_rflow.config as config_module
from ai_rflow.action_executor import execute


SAMPLE_EVENT = {
    "dag_id": "test_dag",
    "task_id": "test_task",
    "run_id": "manual__2024-01-01T00:00:00",
    "execution_date": "2024-01-01T00:00:00",
}


def _make_diagnosis(action="notify", category="transient_error", **kwargs):
    base = {
        "error_category": category,
        "root_cause": "test root cause",
        "confidence": 0.85,
        "recommended_action": action,
        "explanation": "test explanation",
        "suggested_fix": None,
        "_meta": {"model": "test", "input_tokens": 10,
                  "output_tokens": 5, "latency_s": 0.1},
    }
    base.update(kwargs)
    return base


def _set_slack(token: str, channel: str = "#airflow-alerts"):
    """Inject Slack credentials into the live config cache."""
    cfg = config_module._config or {}
    cfg.setdefault("slack", {})["bot_token"] = token
    cfg["slack"]["channel"] = channel
    config_module._config = cfg


# ── Notify action ─────────────────────────────────────────────────────────

class TestNotifyAction:
    def test_fails_without_token(self):
        _set_slack("")
        report = execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        assert report["success"] is False
        assert "not configured" in report["details"]

    @patch("ai_rflow.action_executor.requests.post")
    def test_sends_slack_message(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        report = execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        assert report["success"] is True
        assert report["action_taken"] == "notify"
        mock_post.assert_called_once()

    @patch("ai_rflow.action_executor.requests.post")
    def test_slack_message_contains_dag_info(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        sent_text = mock_post.call_args.kwargs["json"]["text"]
        assert "test_dag" in sent_text
        assert "test_task" in sent_text

    @patch("ai_rflow.action_executor.requests.post")
    def test_slack_message_contains_category(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("notify", category="resource_error"))
        sent_text = mock_post.call_args.kwargs["json"]["text"]
        assert "resource_error" in sent_text

    @patch("ai_rflow.action_executor.requests.post")
    def test_slack_api_error_returns_failure(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": False, "error": "not_in_channel"}),
        )
        report = execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        assert report["success"] is False
        assert "not_in_channel" in report["details"]

    @patch("ai_rflow.action_executor.requests.post")
    def test_slack_network_error(self, mock_post):
        from requests.exceptions import ConnectionError
        _set_slack("xoxb-test")
        mock_post.side_effect = ConnectionError("Connection refused")
        report = execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        assert report["success"] is False
        assert "Connection refused" in report["details"]

    @patch("ai_rflow.action_executor.requests.post")
    def test_slack_message_shows_dict_fix(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        diag = _make_diagnosis("notify",
                               suggested_fix={"find": "emial", "replace": "email"})
        execute(SAMPLE_EVENT, diag)
        sent_text = mock_post.call_args.kwargs["json"]["text"]
        assert "emial" in sent_text
        assert "email" in sent_text

    @patch("ai_rflow.action_executor.requests.post")
    def test_slack_message_shows_string_fix(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        diag = _make_diagnosis("notify", suggested_fix="Fix the SQL query")
        execute(SAMPLE_EVENT, diag)
        sent_text = mock_post.call_args.kwargs["json"]["text"]
        assert "Fix the SQL query" in sent_text

    @patch("ai_rflow.action_executor.requests.post")
    def test_sends_to_configured_channel(self, mock_post):
        _set_slack("xoxb-test", channel="#my-channel")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        sent_channel = mock_post.call_args.kwargs["json"]["channel"]
        assert sent_channel == "#my-channel"

    @patch("ai_rflow.action_executor.requests.post")
    def test_uses_bearer_auth(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        headers = mock_post.call_args.kwargs["headers"]
        assert headers["Authorization"] == "Bearer xoxb-test"


# ── Retry action ──────────────────────────────────────────────────────────

class TestRetryAction:
    @patch("ai_rflow.action_executor.requests.post")
    def test_clears_task_instance(self, mock_post):
        _set_slack("")
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        report = execute(SAMPLE_EVENT, _make_diagnosis("retry"))
        assert report["success"] is True
        assert report["action_taken"] == "retry"
        assert "cleared for retry" in report["details"]

    @patch("ai_rflow.action_executor.requests.post")
    def test_sends_correct_payload(self, mock_post):
        _set_slack("")
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        execute(SAMPLE_EVENT, _make_diagnosis("retry"))
        payload = mock_post.call_args_list[0].kwargs["json"]
        assert payload["dag_run_id"] == "manual__2024-01-01T00:00:00"
        assert payload["task_ids"] == ["test_task"]
        assert payload["only_failed"] is True
        assert payload["dry_run"] is False

    @patch("ai_rflow.action_executor.requests.post")
    def test_uses_correct_url(self, mock_post):
        _set_slack("")
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        execute(SAMPLE_EVENT, _make_diagnosis("retry"))
        url = mock_post.call_args_list[0].args[0]
        assert "dags/test_dag/clearTaskInstances" in url

    @patch("ai_rflow.action_executor.requests.post")
    def test_retry_failure_returns_error(self, mock_post):
        from requests.exceptions import HTTPError
        _set_slack("")
        mock_post.side_effect = HTTPError("400 Bad Request")
        report = execute(SAMPLE_EVENT, _make_diagnosis("retry"))
        assert report["success"] is False
        assert "400 Bad Request" in report["details"]

    @patch("ai_rflow.action_executor.requests.post")
    def test_uses_run_id_not_execution_date(self, mock_post):
        _set_slack("")
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        event = {**SAMPLE_EVENT, "run_id": "my_custom_run_id"}
        execute(event, _make_diagnosis("retry"))
        payload = mock_post.call_args_list[0].kwargs["json"]
        assert payload["dag_run_id"] == "my_custom_run_id"

    @patch("ai_rflow.action_executor.requests.post")
    def test_falls_back_to_execution_date_if_no_run_id(self, mock_post):
        _set_slack("")
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        event = {"dag_id": "d", "task_id": "t",
                 "execution_date": "2024-01-01T00:00:00"}
        execute(event, _make_diagnosis("retry"))
        payload = mock_post.call_args_list[0].kwargs["json"]
        assert payload["dag_run_id"] == "2024-01-01T00:00:00"

    @patch("ai_rflow.action_executor.requests.post")
    def test_retry_also_sends_slack(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("retry"))
        # 2 calls: Airflow API + Slack
        assert mock_post.call_count == 2
        slack_text = mock_post.call_args_list[1].kwargs["json"]["text"]
        assert "AUTO-RETRY" in slack_text


# ── Escalate action ──────────────────────────────────────────────────────

class TestEscalateAction:
    @patch("ai_rflow.action_executor.requests.post")
    def test_marks_human_approval(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        report = execute(SAMPLE_EVENT, _make_diagnosis("escalate"))
        assert report["action_taken"] == "escalate"
        assert "awaiting human approval" in report["details"]

    @patch("ai_rflow.action_executor.requests.post")
    def test_slack_message_has_approval_note(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("escalate"))
        sent_text = mock_post.call_args.kwargs["json"]["text"]
        assert "Human approval required" in sent_text
        assert ":rotating_light:" in sent_text

    def test_escalate_without_slack_still_returns(self):
        _set_slack("")
        report = execute(SAMPLE_EVENT, _make_diagnosis("escalate"))
        assert report["action_taken"] == "escalate"
        assert "awaiting human approval" in report["details"]


# ── Fix and retry action ─────────────────────────────────────────────────

class TestFixAndRetryAction:
    @patch("ai_rflow.action_executor.apply_fix")
    @patch("ai_rflow.action_executor.requests.post")
    def test_successful_fix_and_retry(self, mock_post, mock_apply):
        _set_slack("")
        mock_apply.return_value = {
            "success": True,
            "details": "Fixed 'emial' → 'email'",
            "backup": "/backups/dag.bak",
        }
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        diag = _make_diagnosis(
            "fix_and_retry",
            suggested_fix={"find": "emial", "replace": "email"},
        )
        report = execute(SAMPLE_EVENT, diag)
        assert report["action_taken"] == "fix_and_retry"
        assert report["success"] is True
        assert "backup" in report

    def test_no_suggested_fix_fails(self):
        _set_slack("")
        diag = _make_diagnosis("fix_and_retry", suggested_fix=None)
        report = execute(SAMPLE_EVENT, diag)
        assert report["success"] is False
        assert "No suggested_fix" in report["details"]

    @patch("ai_rflow.action_executor.apply_fix")
    def test_fix_failure_returns_error(self, mock_apply):
        _set_slack("")
        mock_apply.return_value = {
            "success": False,
            "details": "Pattern not found",
        }
        diag = _make_diagnosis(
            "fix_and_retry",
            suggested_fix={"find": "xyz", "replace": "abc"},
        )
        report = execute(SAMPLE_EVENT, diag)
        assert report["success"] is False
        assert "Fix failed" in report["details"]

    @patch("ai_rflow.action_executor.apply_fix")
    @patch("ai_rflow.action_executor.requests.post")
    def test_converts_dict_fix_to_json_string(self, mock_post, mock_apply):
        _set_slack("")
        mock_apply.return_value = {"success": True, "details": "ok"}
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        diag = _make_diagnosis(
            "fix_and_retry",
            suggested_fix={"find": "old", "replace": "new"},
        )
        execute(SAMPLE_EVENT, diag)
        fix_arg = mock_apply.call_args.args[1]
        parsed = json.loads(fix_arg)
        assert parsed["find"] == "old"
        assert parsed["replace"] == "new"

    @patch("ai_rflow.action_executor.apply_fix")
    @patch("ai_rflow.action_executor.requests.post")
    def test_passes_string_fix_directly(self, mock_post, mock_apply):
        _set_slack("")
        mock_apply.return_value = {"success": True, "details": "ok"}
        mock_post.return_value = MagicMock(
            status_code=200, raise_for_status=MagicMock()
        )
        diag = _make_diagnosis(
            "fix_and_retry",
            suggested_fix='{"find": "x", "replace": "y"}',
        )
        execute(SAMPLE_EVENT, diag)
        fix_arg = mock_apply.call_args.args[1]
        assert fix_arg == '{"find": "x", "replace": "y"}'

    @patch("ai_rflow.action_executor.apply_fix")
    @patch("ai_rflow.action_executor.requests.post")
    def test_notifies_slack_after_successful_fix(self, mock_post, mock_apply):
        _set_slack("xoxb-test")
        mock_apply.return_value = {"success": True, "details": "ok"}
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        diag = _make_diagnosis(
            "fix_and_retry",
            suggested_fix={"find": "a", "replace": "b"},
        )
        execute(SAMPLE_EVENT, diag)
        # 2 posts: retry (Airflow) + Slack notification
        assert mock_post.call_count == 2


# ── Unknown action ────────────────────────────────────────────────────────

class TestUnknownAction:
    def test_unknown_action_falls_back_to_notify(self):
        _set_slack("")
        report = execute(SAMPLE_EVENT, _make_diagnosis("something_weird"))
        assert report["action_taken"] == "notify"
        assert report["success"] is False
        assert "Unknown or disabled action" in report["details"]

    def test_missing_action_defaults_to_escalate(self):
        _set_slack("")
        diag = {"error_category": "unknown", "root_cause": "?",
                "confidence": 0.0, "explanation": "?", "suggested_fix": None,
                "_meta": {}}
        report = execute(SAMPLE_EVENT, diag)
        assert report["action_taken"] == "escalate"

    def test_action_disabled_via_config_falls_back(self):
        """If YAML drops an action from both lists, it's treated as unknown."""
        cfg = config_module._config or {}
        cfg.setdefault("actions", {})["auto"] = ["notify"]
        cfg["actions"]["human_required"] = []
        config_module._config = cfg
        _set_slack("")

        report = execute(SAMPLE_EVENT, _make_diagnosis("retry"))
        assert report["action_taken"] == "notify"
        assert "Unknown or disabled action" in report["details"]


# ── Meta display in Slack ────────────────────────────────────────────────

class TestSlackMessageFormat:
    @patch("ai_rflow.action_executor.requests.post")
    def test_includes_model_info(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        text = mock_post.call_args.kwargs["json"]["text"]
        assert "Model" in text
        assert "Tokens" in text
        assert "Latency" in text

    @patch("ai_rflow.action_executor.requests.post")
    def test_warning_emoji_for_notify(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        execute(SAMPLE_EVENT, _make_diagnosis("notify"))
        text = mock_post.call_args.kwargs["json"]["text"]
        assert ":warning:" in text

    @patch("ai_rflow.action_executor.requests.post")
    def test_no_meta_still_works(self, mock_post):
        _set_slack("xoxb-test")
        mock_post.return_value = MagicMock(
            status_code=200,
            raise_for_status=MagicMock(),
            json=MagicMock(return_value={"ok": True}),
        )
        diag = _make_diagnosis("notify")
        del diag["_meta"]
        report = execute(SAMPLE_EVENT, diag)
        assert report["success"] is True
