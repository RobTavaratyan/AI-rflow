"""
AI Agent for Apache Airflow pipeline failure diagnosis and recovery.

Architecture (4 layers):
    1. Observer Layer     — on_failure_callback → event capture
    2. Agent Core         — log aggregation, PII sanitization, prompt building
    3. Intelligence Layer — Claude API → structured JSON diagnosis
    4. Action Layer       — retry, notify, fix_and_retry, escalate
"""

from ai_rflow.observer import on_task_failure
from ai_rflow.main import handle_failure
from ai_rflow.config import load_config

__all__ = ["on_task_failure", "handle_failure", "load_config"]
__version__ = "0.2.0"
