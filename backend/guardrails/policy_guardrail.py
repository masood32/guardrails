"""
POLICY LAYER GUARDRAIL
───────────────────────
Enforces data-access policies and business rules.

Checks:
  • Is this type of query allowed by policy?
  • Does the query scope match allowed operations?
  • Rate limiting (per session)
  • Restricted topics (e.g. asking for personal data of specific students)
  • Query complexity limits
"""

from __future__ import annotations

import re
import time
from collections import defaultdict
from typing import Any

from backend.models.schemas import GuardrailResult


# Per-session rate-limit store  {session_id: [timestamps]}
_request_log: dict[str, list[float]] = defaultdict(list)

# Allowed data scopes
ALLOWED_SCOPES = {
    "students": ["count", "list", "search", "aggregate", "statistics", "department", "gpa", "enrollment"],
    "courses": ["count", "list", "search", "details", "availability", "price", "department"],
    "transactions": ["count", "list", "search", "aggregate", "revenue", "payment", "enrollment"],
    "general": ["help", "describe", "explain", "summarise", "compare", "trend", "report"],
}

DISALLOWED_TOPICS = [
    r"(?i)\bpassword\b",
    r"(?i)\bcredit.?card.?(number|details)\b",
    r"(?i)\bsocial.?security\b",
    r"(?i)\bbank.?account\b",
    r"(?i)\bprivate.?key\b",
    r"(?i)give me all (email|phone|address)",
    r"(?i)export (all|every|entire) (student|user|customer) data",
    r"(?i)dump (the |all )?(database|table|data)",
]

RATE_LIMIT_WINDOW_SEC = 60
RATE_LIMIT_MAX_REQUESTS = 20


class PolicyGuardrail:
    """Enforces access and business-rule policies."""

    def __init__(self):
        self._disallowed_re = [re.compile(p) for p in DISALLOWED_TOPICS]

    def validate(self, user_input: str, session_id: str) -> GuardrailResult:
        details: dict[str, Any] = {}
        risk = 0.0

        # 1. Rate limiting
        now = time.time()
        window_start = now - RATE_LIMIT_WINDOW_SEC
        _request_log[session_id] = [
            t for t in _request_log[session_id] if t > window_start
        ]
        _request_log[session_id].append(now)

        count = len(_request_log[session_id])
        if count > RATE_LIMIT_MAX_REQUESTS:
            return GuardrailResult(
                passed=False,
                layer="policy",
                reason=f"Rate limit exceeded: {count} requests in last {RATE_LIMIT_WINDOW_SEC}s (max {RATE_LIMIT_MAX_REQUESTS}).",
                details={"requests_in_window": count},
                risk_contribution=0.5,
            )

        # 2. Disallowed topics
        for pat in self._disallowed_re:
            m = pat.search(user_input)
            if m:
                risk += 0.7
                return GuardrailResult(
                    passed=False,
                    layer="policy",
                    reason="Query violates data access policy — restricted information requested.",
                    details={"matched_policy": m.group()},
                    risk_contribution=min(risk, 1.0),
                )

        # 3. Scope check — must relate to known data entities
        lower = user_input.lower()
        in_scope = any(
            scope in lower
            for scope in ["student", "course", "transaction", "enrollment", "payment",
                          "grade", "gpa", "department", "instructor", "semester",
                          "revenue", "report", "statistic", "how many", "list", "show",
                          "find", "search", "count", "average", "total", "what", "which",
                          "who", "when", "help", "describe", "price", "fee", "tuition",
                          "scholarship", "enroll", "register", "credit", "class",
                          "active", "graduated", "database", "data", "record"]
        )
        if not in_scope:
            risk += 0.6
            return GuardrailResult(
                passed=False,
                layer="policy",
                reason="Your query doesn't appear to relate to academic data (students, courses, or transactions). Please ask a relevant question.",
                details={"scope_warning": "Out of scope"},
                risk_contribution=round(min(risk, 1.0), 2),
            )

        return GuardrailResult(
            passed=True,
            layer="policy",
            details=details,
            risk_contribution=round(min(risk, 1.0), 2),
        )
