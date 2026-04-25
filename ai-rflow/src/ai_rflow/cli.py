"""
Command-line interface for ai-rflow.

Usage:
    ai-rflow version
    ai-rflow init [--path PATH] [--force]
    ai-rflow check
"""
from __future__ import annotations

import argparse
import importlib.resources as pkg_resources
import os
import shutil
import sys

import requests

from ai_rflow import __version__
from ai_rflow.config import (
    get as cfg,
    get_env_or,
    load_config,
    reset_cache,
)


def _cmd_version(_args: argparse.Namespace) -> int:
    print(f"ai-rflow {__version__}")
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    dest = os.path.abspath(args.path)
    if os.path.exists(dest) and not args.force:
        print(
            f"Refusing to overwrite existing file: {dest}\n"
            f"Re-run with --force to replace it.",
            file=sys.stderr,
        )
        return 1

    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    src = pkg_resources.files("ai_rflow").joinpath("default_config.yml")
    with pkg_resources.as_file(src) as src_path:
        shutil.copyfile(str(src_path), dest)

    print(f"Wrote config to {dest}")
    print("Next steps:")
    print(f"  export AGENT_CONFIG_PATH={dest}")
    print("  export ANTHROPIC_API_KEY=...")
    print("  export SLACK_BOT_TOKEN=...   # optional, for notifications")
    print("  ai-rflow check")
    return 0


def _mask(value: str) -> str:
    if not value:
        return "(unset)"
    if len(value) <= 8:
        return "***"
    return f"{value[:4]}…{value[-2:]}"


def _cmd_check(_args: argparse.Namespace) -> int:
    """Load config, print effective values, and run connectivity checks."""
    reset_cache()
    cfg_data = load_config()
    if not cfg_data:
        print("No config loaded — using bundled defaults.", file=sys.stderr)

    base_url = get_env_or("airflow", "base_url", "AIRFLOW_BASE_URL",
                          "http://localhost:8080")
    username = get_env_or("airflow", "username", "AIRFLOW_USERNAME", "airflow")
    password = get_env_or("airflow", "password", "AIRFLOW_PASSWORD", "airflow")
    dags_dir = get_env_or("airflow", "dags_dir", "AIRFLOW_DAGS_DIR",
                          "/opt/airflow/dags")

    api_key_env = cfg("llm", "api_key_env", "ANTHROPIC_API_KEY")
    api_key = os.getenv(api_key_env, "")

    slack_enabled = bool(cfg("slack", "enabled", True))
    slack_token = get_env_or("slack", "bot_token", "SLACK_BOT_TOKEN", "")
    slack_channel = get_env_or("slack", "channel", "SLACK_CHANNEL",
                               "#airflow-alerts")

    print("=== ai-rflow configuration ===")
    print(f"  airflow.base_url        : {base_url}")
    print(f"  airflow.username        : {username}")
    print(f"  airflow.password        : {_mask(password)}")
    print(f"  airflow.dags_dir        : {dags_dir}")
    print(f"  llm.model               : {cfg('llm', 'model', '?')}")
    print(f"  llm.max_tokens          : {cfg('llm', 'max_tokens', '?')}")
    print(f"  llm.temperature         : {cfg('llm', 'temperature', '?')}")
    print(f"  llm.api_key_env         : {api_key_env} = {_mask(api_key)}")
    print(f"  slack.enabled           : {slack_enabled}")
    print(f"  slack.channel           : {slack_channel}")
    print(f"  slack.bot_token         : {_mask(slack_token)}")
    print(f"  actions.auto            : {cfg('actions', 'auto', [])}")
    print(f"  actions.human_required  : {cfg('actions', 'human_required', [])}")
    print()

    failures: list[str] = []

    # 1. Anthropic key
    if not api_key:
        failures.append(f"{api_key_env} is not set — Claude calls will fail.")
    else:
        print(f"[ok] {api_key_env} is set")

    # 2. Airflow reachability
    try:
        resp = requests.get(f"{base_url}/health", timeout=5)
        if resp.status_code == 200:
            print(f"[ok] Airflow reachable at {base_url}")
        else:
            failures.append(
                f"Airflow /health at {base_url} returned {resp.status_code}"
            )
    except requests.RequestException as exc:
        failures.append(f"Airflow unreachable at {base_url}: {exc}")

    # 3. Slack (optional)
    if slack_enabled:
        if slack_token:
            print("[ok] Slack bot token is set")
        else:
            failures.append(
                "slack.enabled=true but no bot token set — notifications will be skipped"
            )
    else:
        print("[ok] Slack disabled — skipping token check")

    # 4. DAGs directory
    if os.path.isdir(dags_dir):
        print(f"[ok] DAGs directory exists: {dags_dir}")
    else:
        failures.append(
            f"DAGs directory does not exist: {dags_dir} (fix_and_retry will be a no-op)"
        )

    print()
    if failures:
        print("=== Problems ===", file=sys.stderr)
        for msg in failures:
            print(f"  - {msg}", file=sys.stderr)
        return 1

    print("All checks passed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-rflow",
        description="AI agent for Airflow pipeline failure recovery.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("version", help="Print the installed version.") \
        .set_defaults(func=_cmd_version)

    p_init = sub.add_parser(
        "init",
        help="Write a starter agent_config.yml next to your project.",
    )
    p_init.add_argument(
        "path",
        nargs="?",
        default="agent_config.yml",
        help="Destination path (default: ./agent_config.yml)",
    )
    p_init.add_argument(
        "--force", action="store_true",
        help="Overwrite an existing file at the destination.",
    )
    p_init.set_defaults(func=_cmd_init)

    sub.add_parser(
        "check",
        help="Validate config and connectivity to Airflow / Anthropic / Slack.",
    ).set_defaults(func=_cmd_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
