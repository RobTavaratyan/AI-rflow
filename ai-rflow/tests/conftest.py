"""Shared pytest fixtures.

The global config cache makes tests leak state into each other unless we
reset it between runs. We also preload a known-good in-memory config so
that tests don't depend on file-system discovery order.
"""
from __future__ import annotations

import pytest

import ai_rflow.config as config_module


DEFAULT_TEST_CONFIG = {
    "airflow": {
        "base_url": "http://localhost:8080",
        "username": "airflow",
        "password": "airflow",
        "dags_dir": "/tmp/ai_rflow_test_dags",
    },
    "llm": {
        "model": "claude-sonnet-4-5-20250929",
        "max_tokens": 1024,
        "temperature": 0.0,
        "api_key_env": "ANTHROPIC_API_KEY",
        "system_prompt": None,
    },
    "sanitizer": {
        "enabled": True,
        "patterns": [
            "email", "ip_address", "connection_string", "password",
            "aws_key", "card_number", "phone_number",
        ],
    },
    "actions": {
        "auto": ["retry", "notify", "fix_and_retry"],
        "human_required": ["escalate"],
        "retry": {
            "max_auto_retries": 2,
            "backoff_base_seconds": 10,
            "categories": ["transient_error"],
        },
    },
    "slack": {
        "enabled": True,
        "bot_token": "",
        "channel": "#airflow-alerts",
    },
    "logging": {"level": "INFO", "max_log_lines": 150},
}


@pytest.fixture(autouse=True)
def _reset_config_cache():
    """Each test starts with a fresh, known config."""
    config_module._config = dict(
        (k, dict(v) if isinstance(v, dict) else v)
        for k, v in DEFAULT_TEST_CONFIG.items()
    )
    yield
    config_module._config = None


@pytest.fixture
def set_config(monkeypatch):
    """Helper to patch config keys inline: set_config('slack', 'bot_token', 'xoxb-test')."""
    def _set(section: str, key: str, value):
        cfg = config_module._config or {}
        cfg.setdefault(section, {})[key] = value
        config_module._config = cfg
    return _set
