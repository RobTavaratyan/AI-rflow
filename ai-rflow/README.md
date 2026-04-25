# ai-rflow

`ai-rflow` is a pip-installable Airflow companion that listens for task failures,
asks Claude to diagnose them, and takes a corrective action (retry, notify, apply
a code fix, or escalate). It plugs into any Airflow deployment through a single
`on_failure_callback` and a YAML configuration file.

- Works with Apache Airflow 2.9+
- Uses the Claude API (Anthropic SDK) for diagnosis
- Everything configurable from one YAML file, with `${ENV}` expansion for secrets
- Ships a small CLI (`ai-rflow init`, `ai-rflow check`) for bootstrapping

## Install

From a clone of this repo (you're already in `ai-rflow/`):

```bash
pip install -e .
```

From git directly — the package lives in the `ai-rflow/` subdirectory:

```bash
pip install "git+https://github.com/RobertTavaratsyan/AI-rflow.git#subdirectory=ai-rflow"
```

Inside Airflow containers, install into the same Python environment Airflow
runs in. See [`../airflow-sandbox/docker-compose.yml`](../airflow-sandbox/docker-compose.yml)
for a working example that mounts the source and `pip install -e`s it into
every Airflow service.

## Quickstart

```bash
# 1. Write a config file somewhere Airflow can read it
ai-rflow init /opt/airflow/config/agent_config.yml

# 2. Export secrets (the YAML references these via ${...})
export ANTHROPIC_API_KEY=sk-ant-...
export SLACK_BOT_TOKEN=xoxb-...          # optional
export AGENT_CONFIG_PATH=/opt/airflow/config/agent_config.yml

# 3. Sanity-check the setup
ai-rflow check
```

Then wire the callback into any DAG:

```python
from datetime import datetime
from airflow import DAG
from airflow.operators.python import PythonOperator

from ai_rflow import on_task_failure

DEFAULT_ARGS = {
    "owner": "data-platform",
    "on_failure_callback": on_task_failure,
}

with DAG(
    dag_id="example_pipeline",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
):
    PythonOperator(task_id="do_work", python_callable=lambda: 1 / 0)
```

When `do_work` fails, `ai-rflow`:

1. Fetches the task log from the Airflow REST API.
2. Reads the DAG source file from `airflow.dags_dir`.
3. Sanitizes PII (emails, IPs, secrets, etc.).
4. Sends the full context to Claude.
5. Executes the action Claude recommends.

## Configuration

`ai-rflow` resolves its config file in this order:

1. `$AGENT_CONFIG_PATH`
2. `./config/agent_config.yml`
3. `./agent_config.yml`
4. Bundled `default_config.yml` (shipped inside the package)

Every string value supports `${VAR}` and `${VAR:default}` expansion at load time.

| Key                           | Default                                      | Purpose                                              |
|-------------------------------|----------------------------------------------|------------------------------------------------------|
| `airflow.base_url`            | `${AIRFLOW_BASE_URL:http://localhost:8080}`  | Airflow REST API base URL (used for logs + retries)  |
| `airflow.username`            | `${AIRFLOW_USERNAME:airflow}`                | Basic-auth username for the Airflow API              |
| `airflow.password`            | `${AIRFLOW_PASSWORD:airflow}`                | Basic-auth password for the Airflow API              |
| `airflow.dags_dir`            | `${AIRFLOW_DAGS_DIR:/opt/airflow/dags}`      | Where DAG source files live (for `fix_and_retry`)    |
| `llm.model`                   | `claude-sonnet-4-5-20250929`                 | Claude model id                                      |
| `llm.max_tokens`              | `1024`                                       | Max output tokens                                    |
| `llm.temperature`             | `0.0`                                        | Sampling temperature                                 |
| `llm.api_key_env`             | `ANTHROPIC_API_KEY`                          | Name of the env var holding the Claude key           |
| `llm.system_prompt`           | `null`                                       | Override the built-in system prompt if set           |
| `sanitizer.enabled`           | `true`                                       | Mask PII before sending logs to the LLM              |
| `sanitizer.patterns`          | email, ip_address, … (see default config)    | Which regex groups to mask                           |
| `actions.auto`                | `[retry, notify, fix_and_retry]`             | Actions the agent is allowed to perform unattended   |
| `actions.human_required`      | `[escalate]`                                 | Actions that route to a human via Slack              |
| `actions.retry.max_auto_retries` | `2`                                       | Cap auto-retries per failure                         |
| `slack.enabled`               | `true`                                       | Toggle Slack notifications                           |
| `slack.bot_token`             | `${SLACK_BOT_TOKEN:}`                        | Slack bot token (`xoxb-…`)                           |
| `slack.channel`               | `${SLACK_CHANNEL:#airflow-alerts}`           | Target Slack channel                                 |
| `logging.max_log_lines`       | `150`                                        | Tail length sent to the LLM                          |

## Airflow prerequisites

The agent calls the Airflow REST API for log fetching and task retries, so your
deployment must expose it with basic auth:

```ini
# airflow.cfg — or via env var
AIRFLOW__API__AUTH_BACKENDS=airflow.api.auth.backend.basic_auth
```

The `docker-compose.yml` bundled in this repo already sets that.

## CLI reference

```
ai-rflow version                 # print installed version
ai-rflow init [PATH] [--force]   # write a starter config (default: ./agent_config.yml)
ai-rflow check                   # print effective config and test connectivity
```

## Local demo

The sibling [`airflow-sandbox/`](../airflow-sandbox) directory ships a complete
docker-compose deployment with nine sample failing DAGs:

```bash
cd ../airflow-sandbox
cp .env.example .env   # fill in ANTHROPIC_API_KEY (and optionally SLACK_BOT_TOKEN)
docker compose up -d
# open http://localhost:8080 (airflow / airflow) and trigger any `test_*` DAG
```

## Development

```bash
pip install -e ".[test]"      # just pytest — fast
# or
pip install -e ".[dev]"       # adds apache-airflow for local integration work
python -m pytest tests/ -v
```