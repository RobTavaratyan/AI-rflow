"""
Config — loads agent_config.yml and exposes settings.

Supports ``${VAR}`` and ``${VAR:default}`` expansion inside string values,
so secrets and env-specific knobs can stay in environment variables while
everything else lives in YAML.
"""
from __future__ import annotations

import importlib.resources as pkg_resources
import logging
import os
import re

import yaml

logger = logging.getLogger("ai_agent.config")

_config: dict | None = None

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::([^}]*))?\}")


def _expand_string(value: str) -> str:
    """Expand ``${VAR}`` and ``${VAR:default}`` occurrences inside *value*."""

    def replace(match: re.Match) -> str:
        name = match.group(1)
        default = match.group(2)
        env_value = os.environ.get(name)
        if env_value is not None and env_value != "":
            return env_value
        return default if default is not None else ""

    return _ENV_PATTERN.sub(replace, value)


def expand_env(obj):
    """Recursively expand environment variables in strings within *obj*."""
    if isinstance(obj, str):
        return _expand_string(obj)
    if isinstance(obj, dict):
        return {k: expand_env(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [expand_env(item) for item in obj]
    return obj


def _find_config_path() -> str:
    """Resolve config file path using layered discovery."""
    # 1. Environment variable
    env_path = os.getenv("AGENT_CONFIG_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path

    # 2. CWD-relative (backward compat with docker-compose)
    cwd_path = os.path.join(os.getcwd(), "config", "agent_config.yml")
    if os.path.isfile(cwd_path):
        return cwd_path

    # 3. Local agent_config.yml in CWD (produced by `ai-rflow init`)
    local_path = os.path.join(os.getcwd(), "agent_config.yml")
    if os.path.isfile(local_path):
        return local_path

    # 4. Bundled default config inside the package
    ref = pkg_resources.files("ai_rflow").joinpath("default_config.yml")
    ref_path = str(ref)
    return ref_path


def load_config(path: str | None = None) -> dict:
    """Load and cache the YAML configuration (with env-var expansion)."""
    global _config
    if _config is not None and path is None:
        return _config

    cfg_path = path or _find_config_path()
    try:
        with open(cfg_path, "r") as f:
            raw = yaml.safe_load(f) or {}
        _config = expand_env(raw)
        logger.info("Config loaded from %s", cfg_path)
    except FileNotFoundError:
        logger.warning("Config file not found at %s, using defaults", cfg_path)
        _config = {}
    return _config


def reset_cache() -> None:
    """Drop the cached config. Mainly useful for tests."""
    global _config
    _config = None


def get(section: str, key: str, default=None):
    """Get a config value: get('llm', 'model', 'claude-sonnet-4-5-20250929')."""
    cfg = load_config()
    value = cfg.get(section, {}).get(key, default)
    if value is None:
        return default
    return value


def get_env_or(section: str, key: str, env_var: str, default=None):
    """Resolve a value with this precedence: YAML → env var → default.

    Useful for transitional call sites that used to only read env vars.
    """
    yaml_value = get(section, key, None)
    if yaml_value not in (None, ""):
        return yaml_value
    env_value = os.getenv(env_var)
    if env_value not in (None, ""):
        return env_value
    return default
