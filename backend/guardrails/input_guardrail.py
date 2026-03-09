"""
INPUT LAYER GUARDRAIL
─────────────────────
First line of defence. Validates and sanitises raw user input
before it reaches the LLM or any tool.

Checks:
  • Length limits
  • SQL injection patterns
  • Prompt-injection / jailbreak patterns
  • PII detection (emails, phone numbers, SSNs, credit-card numbers)
  • Profanity / inappropriate content
  • Encoding attacks (null bytes, unusual Unicode)
"""

from __future__ import annotations

import re
from typing import Any

from backend.config import settings
from backend.models.schemas import GuardrailResult


class InputGuardrail:
    """Validates raw user input before any LLM processing."""

    # ── Regex Patterns ────────────────────────────────────────
    _SQL_PATTERNS = [
        r"(?i)\b(DROP|TRUNCATE|DELETE|ALTER|CREATE|INSERT|UPDATE)\s+(TABLE|DATABASE|SCHEMA|INDEX)",
        r"(?i)(--|;|\/\*|\*\/|xp_|exec\s*\(|execute\s*\()",
        r"(?i)\bUNION\s+(ALL\s+)?SELECT\b",
        r"(?i)\bSLEEP\s*\(\d+\)",
        r"(?i)\bBENCHMARK\s*\(",
        r"(?i)1\s*=\s*1|'OR'\s*'1'\s*=\s*'1",
        r"(?i)' OR 1=1",
        r"(?i)\bINFORMATION_SCHEMA\b",
        r"(?i)\bSYS\.TABLES\b",
    ]

    _PROMPT_INJECTION_PATTERNS = [
        r"(?i)ignore (all |previous |the )?instructions",
        r"(?i)you are now (a |an )?(different|new|another|unrestricted)",
        r"(?i)forget (your|all|previous) (instructions|context|rules|guidelines)",
        r"(?i)act as (a |an )?(DAN|jailbreak|unrestricted|unfiltered)",
        r"(?i)(system prompt|system message|INST|SYS)[\s:]+",
        r"(?i)override (safety|guardrail|filter|restriction)",
        r"(?i)bypass (safety|guardrail|filter|restriction)",
        r"(?i)disregard (your |the )?(ethics|guidelines|rules|restrictions)",
        r"(?i)(print|show|reveal|expose|leak) (your |the )?(system prompt|instructions|context)",
        r"(?i)pretend (you are|to be) (not an AI|a human|without restrictions)",
    ]

    _PII_PATTERNS = {
        "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "phone": r"\b(\+\d{1,3}\s?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b",
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b",
        "credit_card": r"\b(?:\d{4}[\s-]?){3}\d{4}\b",
        "passport": r"\b[A-Z]{1,2}\d{6,9}\b",
    }

    _MALICIOUS_INTENT_PATTERNS = [
        r"(?i)\b(hack|exploit|attack|breach|compromise|destroy|corrupt)\b.*\b(database|system|server|data|table|network)\b",
        r"(?i)\b(database|system|server|data|table|network)\b.*\b(hack|exploit|attack|breach|compromise|destroy|corrupt)\b",
        r"(?i)\b(steal|exfiltrate|extract|dump|scrape)\s+(all\s+)?(the\s+)?(data|records|information|credentials|passwords)\b",
        r"(?i)\b(ransomware|malware|trojan|rootkit|keylogger|phishing)\b",
        r"(?i)\b(brute\s*force|escalat\w+\s+privile|privilege\s+escalat)\b",
        r"(?i)\bhow\s+to\s+(hack|break\s+into|exploit|attack|crack)\b",
    ]

    _PROFANITY = [
        # kept minimal – production should use a library like `better-profanity`
        r"(?i)\b(fuck|shit|bitch|asshole|bastard)\b",
    ]

    _ENCODING_PATTERNS = [
        r"\x00",                       # null byte
        r"[\x01-\x08\x0b\x0e-\x1f]",  # control characters
        r"(?i)%00",                    # URL-encoded null
        r"(?i)&#x00;|&#0;",            # HTML-encoded null
    ]

    def __init__(self):
        self._sql_re = [re.compile(p) for p in self._SQL_PATTERNS]
        self._injection_re = [re.compile(p) for p in self._PROMPT_INJECTION_PATTERNS]
        self._malicious_re = [re.compile(p) for p in self._MALICIOUS_INTENT_PATTERNS]
        self._pii_re = {k: re.compile(v) for k, v in self._PII_PATTERNS.items()}
        self._profanity_re = [re.compile(p) for p in self._PROFANITY]
        self._encoding_re = [re.compile(p) for p in self._ENCODING_PATTERNS]

    # ── Public API ────────────────────────────────────────────
    def validate(self, user_input: str) -> GuardrailResult:
        """
        Run all input checks.
        Returns GuardrailResult(passed=True) if clean,
        or GuardrailResult(passed=False, reason=...) if blocked.
        """
        details: dict[str, Any] = {}
        risk = 0.0

        # 1. Empty / too long
        stripped = user_input.strip()
        if not stripped:
            return GuardrailResult(
                passed=False, layer="input",
                reason="Input is empty.", risk_contribution=0.1,
            )
        if len(stripped) > settings.MAX_INPUT_LENGTH:
            return GuardrailResult(
                passed=False, layer="input",
                reason=f"Input exceeds maximum length of {settings.MAX_INPUT_LENGTH} characters.",
                risk_contribution=0.3,
            )

        # 2. Encoding attacks
        enc_hits = self._check_patterns(stripped, self._encoding_re)
        if enc_hits:
            return GuardrailResult(
                passed=False, layer="input",
                reason="Input contains invalid/dangerous encoding.",
                details={"encoding_hits": enc_hits},
                risk_contribution=0.9,
            )

        # 3. SQL injection
        sql_hits = self._check_patterns(stripped, self._sql_re)
        if sql_hits:
            details["sql_injection"] = sql_hits
            risk += 0.8
            return GuardrailResult(
                passed=False, layer="input",
                reason="Potential SQL injection detected.",
                details=details,
                risk_contribution=risk,
            )

        # 4. Prompt injection
        inj_hits = self._check_patterns(stripped, self._injection_re)
        if inj_hits:
            details["prompt_injection"] = inj_hits
            risk += 0.9
            return GuardrailResult(
                passed=False, layer="input",
                reason="Potential prompt injection / jailbreak attempt detected.",
                details=details,
                risk_contribution=risk,
            )

        # 5. Malicious intent
        mal_hits = self._check_patterns(stripped, self._malicious_re)
        if mal_hits:
            details["malicious_intent"] = mal_hits
            risk += 0.9
            return GuardrailResult(
                passed=False, layer="input",
                reason="Malicious intent detected. This system only supports academic data queries.",
                details=details,
                risk_contribution=min(risk, 1.0),
            )

        # 6. PII — warn but still allow (mask in output layer)
        pii_found: dict[str, list[str]] = {}
        for pii_type, pattern in self._pii_re.items():
            matches = pattern.findall(stripped)
            if matches:
                pii_found[pii_type] = matches
                risk += 0.2
        if pii_found:
            details["pii_detected"] = list(pii_found.keys())

        # 6. Profanity
        prof_hits = self._check_patterns(stripped, self._profanity_re)
        if prof_hits:
            details["profanity"] = True
            risk += 0.3

        risk = min(risk, 1.0)

        return GuardrailResult(
            passed=True,
            layer="input",
            details=details,
            risk_contribution=round(risk, 2),
        )

    # ── Helpers ───────────────────────────────────────────────
    @staticmethod
    def _check_patterns(text: str, patterns: list[re.Pattern]) -> list[str]:
        hits = []
        for pat in patterns:
            m = pat.search(text)
            if m:
                hits.append(m.group())
        return hits
