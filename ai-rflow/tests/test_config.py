"""Tests for the config module — YAML configuration loading."""

import os
import tempfile

import pytest

import ai_rflow.config as config_module
from ai_rflow.config import (
    expand_env,
    get,
    get_env_or,
    load_config,
)


@pytest.fixture(autouse=True)
def _fresh_cache():
    """This module's tests want full control over the cache."""
    config_module._config = None
    yield
    config_module._config = None


class TestLoadConfig:
    def test_loads_yaml_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            f.write("llm:\n  model: test-model\n  max_tokens: 512\n")
            f.flush()
            try:
                cfg = load_config(f.name)
                assert cfg["llm"]["model"] == "test-model"
                assert cfg["llm"]["max_tokens"] == 512
            finally:
                os.unlink(f.name)

    def test_caches_config(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            f.write("key: value1\n")
            f.flush()
            try:
                load_config(f.name)
                with open(f.name, "w") as f2:
                    f2.write("key: value2\n")
                cfg2 = load_config()
                assert cfg2["key"] == "value1"
            finally:
                os.unlink(f.name)

    def test_explicit_path_bypasses_cache(self):
        config_module._config = {"cached": True}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            f.write("fresh: true\n")
            f.flush()
            try:
                cfg = load_config(f.name)
                assert cfg.get("fresh") is True
            finally:
                os.unlink(f.name)

    def test_missing_file_returns_empty_dict(self):
        cfg = load_config("/nonexistent/path/config.yml")
        assert cfg == {}

    def test_loads_real_config(self):
        # Use the bundled default config — always shipped with the package.
        import ai_rflow
        config_path = os.path.join(
            os.path.dirname(os.path.abspath(ai_rflow.__file__)),
            "default_config.yml",
        )
        cfg = load_config(config_path)
        assert "llm" in cfg
        assert "actions" in cfg
        assert "slack" in cfg


class TestGet:
    def test_returns_value(self):
        config_module._config = {"llm": {"model": "test"}}
        assert get("llm", "model") == "test"

    def test_returns_default_for_missing_key(self):
        config_module._config = {"llm": {}}
        assert get("llm", "model", "fallback") == "fallback"

    def test_returns_default_for_missing_section(self):
        config_module._config = {}
        assert get("llm", "model", "fallback") == "fallback"

    def test_returns_none_default(self):
        config_module._config = {}
        assert get("llm", "model") is None

    def test_returns_default_when_value_is_none(self):
        config_module._config = {"llm": {"system_prompt": None}}
        # An explicit null in YAML should fall back to the supplied default.
        assert get("llm", "system_prompt", "fallback") == "fallback"

    def test_nested_int_value(self):
        config_module._config = {"llm": {"max_tokens": 2048}}
        assert get("llm", "max_tokens") == 2048

    def test_nested_list_value(self):
        config_module._config = {"actions": {"auto": ["retry", "notify"]}}
        assert get("actions", "auto") == ["retry", "notify"]


class TestEnvExpansion:
    def test_expands_simple_var(self, monkeypatch):
        monkeypatch.setenv("AIR_RFLOW_TEST_VAL", "hello")
        assert expand_env("${AIR_RFLOW_TEST_VAL}") == "hello"

    def test_expands_with_default_when_missing(self, monkeypatch):
        monkeypatch.delenv("AIR_RFLOW_MISSING", raising=False)
        assert expand_env("${AIR_RFLOW_MISSING:fallback}") == "fallback"

    def test_env_takes_precedence_over_default(self, monkeypatch):
        monkeypatch.setenv("AIR_RFLOW_TEST_VAL", "from_env")
        assert expand_env("${AIR_RFLOW_TEST_VAL:default}") == "from_env"

    def test_empty_env_uses_default(self, monkeypatch):
        monkeypatch.setenv("AIR_RFLOW_EMPTY", "")
        assert expand_env("${AIR_RFLOW_EMPTY:fallback}") == "fallback"

    def test_empty_env_no_default_yields_empty(self, monkeypatch):
        monkeypatch.delenv("AIR_RFLOW_MISSING", raising=False)
        assert expand_env("${AIR_RFLOW_MISSING}") == ""

    def test_expands_nested_dict(self, monkeypatch):
        monkeypatch.setenv("AIR_RFLOW_URL", "https://example.com")
        result = expand_env({"airflow": {"base_url": "${AIR_RFLOW_URL}"}})
        assert result["airflow"]["base_url"] == "https://example.com"

    def test_expands_list_items(self, monkeypatch):
        monkeypatch.setenv("AIR_RFLOW_ITEM", "x")
        result = expand_env(["${AIR_RFLOW_ITEM}", "plain"])
        assert result == ["x", "plain"]

    def test_load_config_applies_expansion(self, monkeypatch):
        monkeypatch.setenv("AIR_RFLOW_MODEL", "custom-model")
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            f.write('llm:\n  model: "${AIR_RFLOW_MODEL}"\n')
            f.flush()
            try:
                cfg = load_config(f.name)
                assert cfg["llm"]["model"] == "custom-model"
            finally:
                os.unlink(f.name)


class TestGetEnvOr:
    def test_returns_yaml_value(self, monkeypatch):
        config_module._config = {"airflow": {"base_url": "http://from-yaml"}}
        monkeypatch.setenv("AIRFLOW_BASE_URL", "http://from-env")
        assert get_env_or("airflow", "base_url",
                          "AIRFLOW_BASE_URL", "fallback") == "http://from-yaml"

    def test_falls_back_to_env_when_yaml_missing(self, monkeypatch):
        config_module._config = {}
        monkeypatch.setenv("AIRFLOW_BASE_URL", "http://from-env")
        assert get_env_or("airflow", "base_url",
                          "AIRFLOW_BASE_URL", "fallback") == "http://from-env"

    def test_falls_back_to_default_when_both_missing(self, monkeypatch):
        config_module._config = {}
        monkeypatch.delenv("AIRFLOW_BASE_URL", raising=False)
        assert get_env_or("airflow", "base_url",
                          "AIRFLOW_BASE_URL", "fallback") == "fallback"

    def test_empty_yaml_string_falls_back_to_env(self, monkeypatch):
        config_module._config = {"slack": {"bot_token": ""}}
        monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-env")
        assert get_env_or("slack", "bot_token",
                          "SLACK_BOT_TOKEN", "") == "xoxb-env"
