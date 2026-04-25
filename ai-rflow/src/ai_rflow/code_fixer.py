"""
Code Fixer — applies fixes suggested by the LLM to DAG source files.

Reads the source code of a failed DAG, applies the patch suggested by
Claude, and writes the corrected file back. Always creates a backup
before modifying anything.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
from datetime import datetime

from ai_rflow.config import get_env_or

logger = logging.getLogger("ai_agent.code_fixer")


def _dags_dir() -> str:
    return get_env_or("airflow", "dags_dir", "AIRFLOW_DAGS_DIR",
                      "/opt/airflow/dags")


def _backup_dir() -> str:
    return os.path.join(_dags_dir(), ".backups")


def read_dag_source(dag_id: str) -> str | None:
    """Read the source code of a DAG file by scanning the dags directory.

    Returns the file content or None if not found.
    """
    dags_dir = _dags_dir()
    if not os.path.isdir(dags_dir):
        logger.warning("DAGs directory does not exist: %s", dags_dir)
        return None
    for fname in os.listdir(dags_dir):
        if not fname.endswith(".py"):
            continue
        fpath = os.path.join(dags_dir, fname)
        try:
            with open(fpath, "r") as f:
                content = f.read()
            if f'dag_id="{dag_id}"' in content or f"dag_id='{dag_id}'" in content:
                return content
        except OSError:
            continue
    return None


def get_dag_file_path(dag_id: str) -> str | None:
    """Find the file path of a DAG by its dag_id."""
    dags_dir = _dags_dir()
    if not os.path.isdir(dags_dir):
        return None
    for fname in os.listdir(dags_dir):
        if not fname.endswith(".py"):
            continue
        fpath = os.path.join(dags_dir, fname)
        try:
            with open(fpath, "r") as f:
                content = f.read()
            if f'dag_id="{dag_id}"' in content or f"dag_id='{dag_id}'" in content:
                return fpath
        except OSError:
            continue
    return None


def apply_fix(dag_id: str, suggested_fix: str) -> dict:
    """Apply a code fix suggested by the LLM to the DAG source file.

    The suggested_fix should contain a JSON-like instruction with:
      - "find": the string to search for in the source
      - "replace": the replacement string

    Or it can be a plain text description containing old→new patterns
    that we parse heuristically.

    Returns a report dict.
    """
    dag_path = get_dag_file_path(dag_id)
    if not dag_path:
        return {"success": False, "details": f"DAG file for '{dag_id}' not found"}

    with open(dag_path, "r") as f:
        original_content = f.read()

    # Try to extract find/replace from the suggested fix
    find_str, replace_str = _parse_fix_instruction(suggested_fix)

    if not find_str:
        logger.warning("Could not parse fix instruction: %s", suggested_fix[:200])
        return {"success": False,
                "details": "Could not parse fix instruction from LLM"}

    if find_str not in original_content:
        logger.warning("Find string not found in DAG source: %s", find_str[:100])
        return {"success": False,
                "details": f"Pattern not found in DAG source: {find_str[:80]}"}

    # Create backup
    backup_dir = _backup_dir()
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"{os.path.basename(dag_path)}.{ts}.bak"
    backup_path = os.path.join(backup_dir, backup_name)
    shutil.copy2(dag_path, backup_path)
    logger.info("Backup created: %s", backup_path)

    # Apply fix
    new_content = original_content.replace(find_str, replace_str, 1)

    with open(dag_path, "w") as f:
        f.write(new_content)

    logger.info("Fix applied to %s: '%s' → '%s'",
                dag_path, find_str[:60], replace_str[:60])

    return {
        "success": True,
        "details": f"Fixed '{find_str[:60]}' → '{replace_str[:60]}' in {os.path.basename(dag_path)}",
        "backup": backup_path,
    }


def _parse_fix_instruction(text: str) -> tuple[str | None, str | None]:
    """Extract find/replace strings from a fix instruction.

    Supports multiple formats:
    1. JSON-like: {"find": "...", "replace": "..."}
    2. Arrow notation: `old_code` → `new_code`
    3. Replace notation: Replace "old" with "new"
    """
    if not text:
        return None, None

    # Format 1: JSON-like with find/replace keys
    import json
    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and "find" in obj and "replace" in obj:
            return obj["find"], obj["replace"]
    except (json.JSONDecodeError, TypeError):
        pass

    # Format 2: look for ```old``` → ```new``` or `old` → `new`
    arrow_match = re.search(
        r'`([^`]+)`\s*(?:→|->|=>)\s*`([^`]+)`', text
    )
    if arrow_match:
        return arrow_match.group(1), arrow_match.group(2)

    # Format 3: Replace "old" with "new"
    replace_match = re.search(
        r'[Rr]eplace\s+["\']([^"\']+)["\']\s+with\s+["\']([^"\']+)["\']',
        text,
    )
    if replace_match:
        return replace_match.group(1), replace_match.group(2)

    # Format 4: look for find/replace in text with quotes
    find_match = re.search(r'find["\s:]+(["\'])(.+?)\1', text, re.IGNORECASE)
    repl_match = re.search(r'replace["\s:]+(["\'])(.+?)\1', text, re.IGNORECASE)
    if find_match and repl_match:
        return find_match.group(2), repl_match.group(2)

    return None, None
