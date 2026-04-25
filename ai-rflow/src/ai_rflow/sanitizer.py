"""
Sanitizer — masks PII and sensitive data before sending logs to the LLM.
"""
from __future__ import annotations

import re

# Compiled patterns for performance
_PATTERNS: list[tuple[re.Pattern, str]] = [
    # Email addresses
    (re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"), "[EMAIL]"),
    # IP addresses (IPv4)
    (re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "[IP_ADDR]"),
    # Connection strings with passwords
    (re.compile(
        r"((?:postgresql|mysql|mongodb|redis)://\w+:)"
        r"[^@\s]+"
        r"(@)"
    ), r"\1[PASSWORD]\2"),
    # Generic password fields in key=value
    (re.compile(
        r"((?:password|passwd|pwd|secret|token|api_key|apikey)"
        r"\s*[=:]\s*)"
        r"\S+",
        re.IGNORECASE,
    ), r"\1[REDACTED]"),
    # AWS access keys
    (re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}"), "[AWS_KEY]"),
    # Credit card numbers (basic)
    (re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b"), "[CARD_NUMBER]"),
    # Phone numbers (international format)
    (re.compile(r"\+?\d{1,3}[-.\s]?\(?\d{1,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{4}"),
     "[PHONE]"),
]


def sanitize(text: str) -> str:
    """Apply all PII-masking patterns to *text* and return the sanitized result."""
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
