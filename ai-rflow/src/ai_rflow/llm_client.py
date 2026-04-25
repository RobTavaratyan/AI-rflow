"""
LLM Client — communicates with the Claude API via the Anthropic SDK.
"""

import json
import logging
import os
import time

import anthropic

from ai_rflow.config import get as cfg

logger = logging.getLogger("ai_agent.llm_client")


def _get_client() -> anthropic.Anthropic:
    api_key_env = cfg("llm", "api_key_env", "ANTHROPIC_API_KEY")
    api_key = os.getenv(api_key_env)
    if not api_key:
        raise RuntimeError(
            f"{api_key_env} environment variable is not set"
        )
    return anthropic.Anthropic(api_key=api_key)


def analyze_failure(system_prompt: str,
                    messages: list[dict]) -> dict:
    """Send the failure context to Claude and return a structured diagnosis.

    Returns a dict with keys: error_category, root_cause, confidence,
    recommended_action, explanation, suggested_fix.

    Also includes metadata: model, input_tokens, output_tokens, latency_s.
    """
    model = cfg("llm", "model", "claude-sonnet-4-5-20250929")
    max_tokens = cfg("llm", "max_tokens", 1024)
    temperature = cfg("llm", "temperature", 0.0)

    client = _get_client()
    t0 = time.time()

    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=system_prompt,
        messages=messages,
    )

    latency = time.time() - t0
    raw_text = response.content[0].text
    usage = response.usage

    logger.info(
        "LLM response received in %.2fs (in=%d out=%d tokens)",
        latency, usage.input_tokens, usage.output_tokens,
    )

    # Parse JSON from the response (handle markdown code fences)
    json_str = raw_text.strip()
    if json_str.startswith("```"):
        # Strip ```json ... ```
        lines = json_str.splitlines()
        lines = [l for l in lines if not l.strip().startswith("```")]
        json_str = "\n".join(lines)

    try:
        diagnosis = json.loads(json_str)
    except json.JSONDecodeError:
        logger.error("Failed to parse LLM response as JSON: %s", raw_text[:200])
        diagnosis = {
            "error_category": "unknown",
            "root_cause": "LLM response was not valid JSON",
            "confidence": 0.0,
            "recommended_action": "escalate",
            "explanation": raw_text[:500],
            "suggested_fix": None,
        }

    diagnosis["_meta"] = {
        "model": model,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "latency_s": round(latency, 2),
    }

    return diagnosis
