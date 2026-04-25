"""Tests for the ai-rflow CLI."""

import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from ai_rflow import __version__
from ai_rflow.cli import main


class TestVersionCommand:
    def test_prints_version(self, capsys):
        rc = main(["version"])
        out = capsys.readouterr().out
        assert rc == 0
        assert __version__ in out


class TestInitCommand:
    def test_writes_config_file(self, tmp_path, capsys):
        dest = tmp_path / "agent_config.yml"
        rc = main(["init", str(dest)])
        assert rc == 0
        assert dest.exists()
        content = dest.read_text()
        assert "llm:" in content
        assert "actions:" in content

    def test_refuses_to_overwrite(self, tmp_path, capsys):
        dest = tmp_path / "agent_config.yml"
        dest.write_text("existing: true\n")
        rc = main(["init", str(dest)])
        assert rc == 1
        assert dest.read_text() == "existing: true\n"

    def test_force_overwrites(self, tmp_path):
        dest = tmp_path / "agent_config.yml"
        dest.write_text("old: true\n")
        rc = main(["init", str(dest), "--force"])
        assert rc == 0
        assert "llm:" in dest.read_text()

    def test_default_path(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        rc = main(["init"])
        assert rc == 0
        assert (tmp_path / "agent_config.yml").exists()


class TestCheckCommand:
    @patch("ai_rflow.cli.requests.get")
    def test_fails_without_api_key(self, mock_get, monkeypatch, tmp_path):
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.setenv("AGENT_CONFIG_PATH", "/nonexistent/path.yml")
        mock_get.return_value = MagicMock(status_code=200)
        monkeypatch.setattr("os.path.isdir", lambda _: True)
        rc = main(["check"])
        assert rc == 1

    @patch("ai_rflow.cli.requests.get")
    def test_passes_with_all_set(self, mock_get, monkeypatch, tmp_path):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
        monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test")
        dags = tmp_path / "dags"
        dags.mkdir()
        monkeypatch.setenv("AIRFLOW_DAGS_DIR", str(dags))
        # Point at a config file that doesn't exist so we use bundled defaults.
        monkeypatch.setenv("AGENT_CONFIG_PATH", "/nonexistent/config.yml")

        mock_get.return_value = MagicMock(status_code=200)
        rc = main(["check"])
        assert rc == 0

    @patch("ai_rflow.cli.requests.get")
    def test_fails_when_airflow_unreachable(self, mock_get, monkeypatch, tmp_path):
        import requests
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-key")
        monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test")
        dags = tmp_path / "dags"
        dags.mkdir()
        monkeypatch.setenv("AIRFLOW_DAGS_DIR", str(dags))
        monkeypatch.setenv("AGENT_CONFIG_PATH", "/nonexistent/config.yml")

        mock_get.side_effect = requests.ConnectionError("refused")
        rc = main(["check"])
        assert rc == 1

    @patch("ai_rflow.cli.requests.get")
    def test_masks_secrets_in_output(self, mock_get, monkeypatch, capsys, tmp_path):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-supersecretkey123")
        monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-supersecrettoken")
        dags = tmp_path / "dags"
        dags.mkdir()
        monkeypatch.setenv("AIRFLOW_DAGS_DIR", str(dags))
        monkeypatch.setenv("AGENT_CONFIG_PATH", "/nonexistent/config.yml")

        mock_get.return_value = MagicMock(status_code=200)
        main(["check"])
        out = capsys.readouterr().out
        assert "supersecretkey123" not in out
        assert "supersecrettoken" not in out
