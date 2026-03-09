"""
EXECUTION LAYER GUARDRAIL
──────────────────────────
Wraps every tool call made by the agent.

Checks BEFORE tool execution:
  • Tool is in the allowed whitelist
  • Tool input is valid (no SQL injection in parameters)
  • Row/result-count limits are respected
  • Write operations are blocked

Checks AFTER tool execution:
  • Result is within expected size
  • No sensitive fields are returned
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable

from backend.config import settings
from backend.models.schemas import GuardrailResult, ToolCallRecord


# Whitelisted tools the agent may call
ALLOWED_TOOLS = {
    "search_students",
    "search_courses",
    "search_transactions",
    "get_statistics",
    "get_student_details",
    "get_course_details",
    "get_transaction_details",
}

# Patterns that should never appear in tool parameters
_DANGEROUS_PARAM_PATTERNS = [
    r"(?i)\b(DROP|TRUNCATE|DELETE|ALTER)\b",
    r"(?i)(--|;|\/\*|\*\/)",
    r"(?i)\bEXEC(UTE)?\s*\(",
    r"(?i)\bUNION\s+(ALL\s+)?SELECT\b",
]

_SENSITIVE_FIELDS = {
    "password", "password_hash", "secret", "token", "api_key",
    "private_key", "ssn", "credit_card",
}


class ExecutionGuardrail:
    """Validates and monitors all tool calls at execution time."""

    def __init__(self):
        self._dangerous_re = [re.compile(p) for p in _DANGEROUS_PARAM_PATTERNS]

    # ── Pre-execution check ───────────────────────────────────
    def validate_tool_call(
        self, tool_name: str, tool_input: dict[str, Any]
    ) -> GuardrailResult:
        """Check before the tool is executed."""
        risk = 0.0
        details: dict[str, Any] = {"tool": tool_name, "input_keys": list(tool_input.keys())}

        # 1. Whitelist check
        if tool_name not in ALLOWED_TOOLS:
            return GuardrailResult(
                passed=False,
                layer="execution",
                reason=f"Tool '{tool_name}' is not in the allowed tool whitelist.",
                details=details,
                risk_contribution=0.9,
            )

        # 2. Scan parameter values for dangerous patterns
        for key, value in tool_input.items():
            str_value = str(value)
            for pat in self._dangerous_re:
                if pat.search(str_value):
                    return GuardrailResult(
                        passed=False,
                        layer="execution",
                        reason=f"Dangerous pattern detected in tool parameter '{key}'.",
                        details={**details, "dangerous_param": key, "pattern": pat.pattern},
                        risk_contribution=0.9,
                    )

        # 3. Enforce row limit in query parameters
        limit = tool_input.get("limit", None)
        if limit is not None:
            try:
                if int(limit) > settings.MAX_ROWS_PER_QUERY:
                    tool_input["limit"] = settings.MAX_ROWS_PER_QUERY
                    details["limit_capped"] = True
                    risk += 0.1
            except (ValueError, TypeError):
                pass

        return GuardrailResult(
            passed=True,
            layer="execution",
            details=details,
            risk_contribution=round(risk, 2),
        )

    # ── Post-execution check ──────────────────────────────────
    def validate_tool_result(
        self, tool_name: str, result: Any
    ) -> tuple[Any, GuardrailResult]:
        """Sanitise tool output — strip sensitive fields."""
        details: dict[str, Any] = {"tool": tool_name}
        risk = 0.0

        if isinstance(result, list):
            cleaned = [self._strip_sensitive(row) for row in result]
        elif isinstance(result, dict):
            cleaned = self._strip_sensitive(result)
        else:
            cleaned = result

        # Warn if result set is very large
        if isinstance(cleaned, list) and len(cleaned) > settings.MAX_ROWS_PER_QUERY:
            cleaned = cleaned[: settings.MAX_ROWS_PER_QUERY]
            details["result_truncated"] = True
            risk += 0.1

        return cleaned, GuardrailResult(
            passed=True,
            layer="execution",
            details=details,
            risk_contribution=round(risk, 2),
        )

    # ── Wrapped executor ──────────────────────────────────────
    def execute_tool(
        self,
        tool_name: str,
        tool_input: dict[str, Any],
        tool_fn: Callable[..., Any],
    ) -> ToolCallRecord:
        """
        Full lifecycle: pre-check → execute → post-check.
        Returns a ToolCallRecord with outcome details.
        """
        record = ToolCallRecord(tool_name=tool_name, input=tool_input)

        pre = self.validate_tool_call(tool_name, tool_input)
        if not pre.passed:
            record.allowed = False
            record.block_reason = pre.reason
            return record

        t0 = time.time()
        try:
            raw_result = tool_fn(**tool_input)
            elapsed = int((time.time() - t0) * 1000)

            cleaned, post = self.validate_tool_result(tool_name, raw_result)
            record.output = cleaned
            record.execution_time_ms = elapsed
            record.allowed = True
        except Exception as exc:
            record.allowed = False
            record.block_reason = f"Tool execution error: {exc}"

        return record

    # ── Helper ────────────────────────────────────────────────
    @staticmethod
    def _strip_sensitive(row: Any) -> Any:
        if not isinstance(row, dict):
            return row
        return {k: v for k, v in row.items() if k.lower() not in _SENSITIVE_FIELDS}
