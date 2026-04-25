# airflow-sandbox

A throw-away Apache Airflow 2.9 + PostgreSQL deployment used to demonstrate the
[`ai-rflow`](../ai-rflow) agent end-to-end. Every Airflow service in this
compose file `pip install -e`s the tool from the sibling `../ai-rflow/` folder,
so any code change in the tool takes effect on the next container restart.

## What's inside

- `docker-compose.yml` — Airflow webserver / scheduler / triggerer + Postgres 15
- `dags/` — deliberately-failing DAGs used to trigger the agent:
  - `test_failures.py` — transient, SQL syntax, OOM, data-quality errors
  - `advanced_failures.py` — fixable typos (column/table/date) + an ETL
- `config/agent_config.yml` — the YAML config consumed by `ai-rflow` inside
  the containers (mounted at `/opt/airflow/config/agent_config.yml`)
- `.env` — secrets (gitignored): `ANTHROPIC_API_KEY`, `SLACK_BOT_TOKEN`, …

## Run it

```bash
cd airflow-sandbox

# 1. populate .env with your keys
cat > .env <<'EOF'
ANTHROPIC_API_KEY=sk-ant-...
SLACK_BOT_TOKEN=xoxb-...
SLACK_CHANNEL=#airflow-alerts
EOF

# 2. bring the stack up
docker compose up -d

# 3. open the UI (airflow / airflow)
open http://localhost:8080
```

Trigger any `test_*` DAG from the UI. When the failing task fails, the agent:

1. Fetches the task log via the Airflow REST API.
2. Reads the DAG source from `dags/`.
3. Sanitizes PII and sends the context to Claude.
4. Executes the recommended action (retry / notify / fix_and_retry / escalate).

## Notes

- The compose file mounts `../ai-rflow/` read-write into every Airflow
  service at `/opt/airflow/ai-rflow-src`, then runs `pip install -e` against it
  at container start. Editing the tool source and restarting a container is
  enough — no rebuild.
- Logs live under `./logs/` (gitignored, created by Airflow on first boot).
- The Airflow REST API needs basic-auth enabled; this compose file already
  sets `AIRFLOW__API__AUTH_BACKENDS=airflow.api.auth.backend.basic_auth`.
