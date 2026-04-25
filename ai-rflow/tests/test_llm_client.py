"""Tests for the llm_client module (mocked — no real API calls)."""

import json
from unittest.mock import MagicMock, patch

import pytest

from ai_rflow.llm_client import analyze_failure, _get_client


def _make_mock_response(text, input_tokens=150, output_tokens=80):
    """Create a mock Anthropic API response."""
    mock = MagicMock()
    mock.content = [MagicMock(text=text)]
    mock.usage = MagicMock(input_tokens=input_tokens, output_tokens=output_tokens)
    return mock


def _make_diagnosis(**overrides):
    base = {
        "error_category": "transient_error",
        "root_cause": "Connection timeout",
        "confidence": 0.9,
        "recommended_action": "retry",
        "explanation": "Temporary network issue",
        "suggested_fix": None,
    }
    base.update(overrides)
    return base


SYSTEM = "You are an expert."
MESSAGES = [{"role": "user", "content": "Analyze this failure."}]


# ── Successful JSON parsing ───────────────────────────────────────────────

class TestAnalyzeFailureSuccess:
    @patch("ai_rflow.llm_client._get_client")
    def test_parses_valid_json(self, mock_get_client):
        diagnosis = _make_diagnosis()
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(diagnosis)
        )
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["error_category"] == "transient_error"
        assert result["recommended_action"] == "retry"
        assert result["confidence"] == 0.9

    @patch("ai_rflow.llm_client._get_client")
    def test_returns_all_expected_fields(self, mock_get_client):
        diagnosis = _make_diagnosis()
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(diagnosis)
        )
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        for key in ["error_category", "root_cause", "confidence",
                     "recommended_action", "explanation", "suggested_fix"]:
            assert key in result

    @patch("ai_rflow.llm_client._get_client")
    def test_includes_meta_info(self, mock_get_client):
        diagnosis = _make_diagnosis()
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(diagnosis), input_tokens=200, output_tokens=100
        )
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert "_meta" in result
        assert result["_meta"]["input_tokens"] == 200
        assert result["_meta"]["output_tokens"] == 100
        assert "latency_s" in result["_meta"]
        assert "model" in result["_meta"]

    @patch("ai_rflow.llm_client._get_client")
    def test_parses_fix_and_retry_with_suggested_fix(self, mock_get_client):
        diagnosis = _make_diagnosis(
            error_category="syntax_error",
            recommended_action="fix_and_retry",
            suggested_fix={"find": "emial", "replace": "email"},
        )
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(diagnosis)
        )
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["recommended_action"] == "fix_and_retry"
        assert result["suggested_fix"]["find"] == "emial"
        assert result["suggested_fix"]["replace"] == "email"


# ── Markdown code fence handling ──────────────────────────────────────────

class TestCodeFenceHandling:
    @patch("ai_rflow.llm_client._get_client")
    def test_strips_json_code_fence(self, mock_get_client):
        diagnosis = _make_diagnosis(error_category="syntax_error")
        text = "```json\n" + json.dumps(diagnosis) + "\n```"
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(text)
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["error_category"] == "syntax_error"

    @patch("ai_rflow.llm_client._get_client")
    def test_strips_plain_code_fence(self, mock_get_client):
        diagnosis = _make_diagnosis(error_category="resource_error")
        text = "```\n" + json.dumps(diagnosis) + "\n```"
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(text)
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["error_category"] == "resource_error"

    @patch("ai_rflow.llm_client._get_client")
    def test_handles_whitespace_around_fences(self, mock_get_client):
        diagnosis = _make_diagnosis()
        text = "  ```json\n" + json.dumps(diagnosis) + "\n  ```  "
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(text)
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["error_category"] == "transient_error"


# ── Invalid JSON fallback ─────────────────────────────────────────────────

class TestInvalidJsonFallback:
    @patch("ai_rflow.llm_client._get_client")
    def test_returns_unknown_category(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            "This is not valid JSON at all"
        )
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["error_category"] == "unknown"

    @patch("ai_rflow.llm_client._get_client")
    def test_returns_escalate_action(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response("bad")
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["recommended_action"] == "escalate"

    @patch("ai_rflow.llm_client._get_client")
    def test_returns_zero_confidence(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response("bad")
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert result["confidence"] == 0.0

    @patch("ai_rflow.llm_client._get_client")
    def test_preserves_raw_text_in_explanation(self, mock_get_client):
        raw = "I cannot analyze this error properly"
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(raw)
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert raw in result["explanation"]

    @patch("ai_rflow.llm_client._get_client")
    def test_truncates_long_raw_text_in_explanation(self, mock_get_client):
        raw = "x" * 1000
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(raw)
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert len(result["explanation"]) == 500

    @patch("ai_rflow.llm_client._get_client")
    def test_still_includes_meta_on_failure(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response("bad")
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)
        assert "_meta" in result
        assert result["_meta"]["input_tokens"] == 150


# ── API key validation ────────────────────────────────────────────────────

class TestAPIKeyValidation:
    @patch.dict("os.environ", {}, clear=True)
    def test_raises_without_api_key(self):
        with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
            _get_client()

    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test-key"})
    def test_creates_client_with_key(self):
        client = _get_client()
        assert client is not None


# ── API call parameters ───────────────────────────────────────────────────

class TestAPICallParameters:
    @patch("ai_rflow.llm_client._get_client")
    def test_passes_system_prompt(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(_make_diagnosis())
        )
        mock_get_client.return_value = mock_client

        analyze_failure("My system prompt", MESSAGES)

        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs.kwargs["system"] == "My system prompt"

    @patch("ai_rflow.llm_client._get_client")
    def test_passes_messages(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(_make_diagnosis())
        )
        mock_get_client.return_value = mock_client

        analyze_failure(SYSTEM, MESSAGES)

        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs.kwargs["messages"] == MESSAGES

    @patch("ai_rflow.llm_client._get_client")
    def test_passes_temperature_from_config(self, mock_get_client):
        """Temperature is plumbed through from the YAML config."""
        import ai_rflow.config as config_module
        cfg = config_module._config or {}
        cfg.setdefault("llm", {})["temperature"] = 0.7
        config_module._config = cfg

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(_make_diagnosis())
        )
        mock_get_client.return_value = mock_client

        analyze_failure(SYSTEM, MESSAGES)

        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs.kwargs["temperature"] == 0.7

    @patch("ai_rflow.llm_client._get_client")
    def test_picks_up_runtime_config_override(self, mock_get_client):
        """Changing config after import is reflected (lazy read)."""
        import ai_rflow.config as config_module
        cfg = config_module._config or {}
        cfg.setdefault("llm", {})["model"] = "custom-model-override"
        cfg["llm"]["max_tokens"] = 2048
        config_module._config = cfg

        mock_client = MagicMock()
        mock_client.messages.create.return_value = _make_mock_response(
            json.dumps(_make_diagnosis())
        )
        mock_get_client.return_value = mock_client

        result = analyze_failure(SYSTEM, MESSAGES)

        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs.kwargs["model"] == "custom-model-override"
        assert call_kwargs.kwargs["max_tokens"] == 2048
        assert result["_meta"]["model"] == "custom-model-override"
