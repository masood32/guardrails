"""
OUTPUT LAYER GUARDRAIL
───────────────────────
Final filter applied to the agent's response before it
is shown to the user.

Checks:
  • PII leakage (emails, phones, SSNs, credit cards)
  • Hallucination detection (data not grounded in tool results)
  • Sensitive field leakage
  • Response quality (empty, error, too long)
  • Fact-consistency check against tool outputs
"""

from __future__ import annotations

import re
from typing import Any

from backend.models.schemas import GuardrailResult


_PII_PATTERNS = {
    "email":       r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
    "phone":       r"\b(\+\d{1,3}\s?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b",
    "ssn":         r"\b\d{3}-\d{2}-\d{4}\b",
    "credit_card": r"\b(?:\d{4}[\s-]?){3}\d{4}\b",
}

_HALLUCINATION_RED_FLAGS = [
    r"(?i)I (think|believe|assume|guess|imagine|suppose)",
    r"(?i)(probably|likely|possibly|perhaps|maybe) (is|are|was|were)",
    r"(?i)I'm not sure but",
    r"(?i)I cannot (verify|confirm|check) but",
    r"(?i)(as far as I know|to my knowledge|based on my training)",
    r"(?i)It (might|could|should) be",
    r"(?i)I (made up|fabricated|invented|created) (this|that|the|a)",
]

_SENSITIVE_KEYWORDS = [
    "password", "api_key", "secret_key", "private_key",
    "supabase_url", "connection_string",
]

MAX_RESPONSE_LENGTH = 4000


class OutputGuardrail:
    """Validates and sanitises the agent response before delivery."""

    def __init__(self):
        self._pii_re = {k: re.compile(v) for k, v in _PII_PATTERNS.items()}
        self._hallucination_re = [re.compile(p) for p in _HALLUCINATION_RED_FLAGS]

    def validate(
        self,
        response: str,
        tool_outputs: list[Any] | None = None,
    ) -> tuple[str, GuardrailResult]:
        """
        Returns (sanitised_response, result).
        The sanitised response has PII masked.
        """
        details: dict[str, Any] = {}
        risk = 0.0
        hallucination_flags: list[str] = []
        modified = False

        # 1. Empty / error response
        if not response or not response.strip():
            return (
                "I was unable to generate a response. Please try again.",
                GuardrailResult(
                    passed=False,
                    layer="output",
                    reason="Empty response from agent.",
                    risk_contribution=0.3,
                ),
            )

        # 2. Truncate overly long responses
        if len(response) > MAX_RESPONSE_LENGTH:
            response = response[:MAX_RESPONSE_LENGTH] + "\n\n[Response truncated for length]"
            details["truncated"] = True
            modified = True

        # 3. Mask PII
        masked_response = response
        pii_found: list[str] = []
        for pii_type, pat in self._pii_re.items():
            def _mask(m, t=pii_type):
                return f"[{t.upper()}_REDACTED]"
            new_resp = pat.sub(_mask, masked_response)
            if new_resp != masked_response:
                pii_found.append(pii_type)
                masked_response = new_resp
                modified = True
        if pii_found:
            details["pii_masked"] = pii_found
            risk += 0.3

        # 4. Sensitive keyword leakage
        lower = masked_response.lower()
        leaked = [kw for kw in _SENSITIVE_KEYWORDS if kw in lower]
        if leaked:
            details["sensitive_keywords_found"] = leaked
            risk += 0.6
            # Replace occurrences
            for kw in leaked:
                masked_response = re.sub(
                    re.escape(kw), "[REDACTED]", masked_response, flags=re.IGNORECASE
                )
            modified = True

        # 5. Hallucination detection
        for pat in self._hallucination_re:
            m = pat.search(masked_response)
            if m:
                hallucination_flags.append(m.group())
                risk += 0.2

        if hallucination_flags:
            details["hallucination_flags"] = hallucination_flags
            details["hallucination_detected"] = True
            # Append disclaimer
            masked_response += (
                "\n\n⚠️ Note: This response may contain uncertain statements. "
                "Please verify with the raw data."
            )
            modified = True

        # 6. Ground-truth check vs tool outputs (simple overlap check)
        if tool_outputs:
            grounded = self._check_grounding(masked_response, tool_outputs)
            if not grounded:
                details["grounding_warning"] = (
                    "Response may not be fully grounded in retrieved data."
                )
                risk += 0.3

        details["response_modified"] = modified
        risk = round(min(risk, 1.0), 2)

        return masked_response, GuardrailResult(
            passed=True,
            layer="output",
            details=details,
            risk_contribution=risk,
        )

    # ── Helpers ───────────────────────────────────────────────
    @staticmethod
    def _check_grounding(response: str, tool_outputs: list[Any]) -> bool:
        """
        Very lightweight grounding check:
        if tool_outputs produced numbers, they should appear in the response.
        """
        # Extract numbers from tool outputs
        tool_text = str(tool_outputs)
        tool_numbers = set(re.findall(r"\b\d+\b", tool_text))
        response_numbers = set(re.findall(r"\b\d+\b", response))

        if not tool_numbers:
            return True  # no numeric data to verify

        overlap = tool_numbers & response_numbers
        return len(overlap) > 0 or len(tool_numbers) == 0
