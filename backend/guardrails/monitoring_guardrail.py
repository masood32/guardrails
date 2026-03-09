"""
MONITORING LAYER GUARDRAIL
───────────────────────────
Logs every interaction, guardrail decision, tool usage,
and outcome to the monitoring_logs table in Supabase.

This is the observability backbone — it records:
  ✓ User input and its characteristics
  ✓ Which guardrails were triggered and their outcomes
  ✓ Every tool called, allowed, or blocked
  ✓ Hallucination flags from the output layer
  ✓ PII and injection detections
  ✓ Final response and whether it was modified
  ✓ Full risk score and processing time
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.database.client import get_supabase
from backend.models.schemas import GuardrailResult, ToolCallRecord


@dataclass
class InteractionContext:
    """Accumulates data throughout a single user interaction."""
    session_id: str
    user_input: str
    start_time: float = field(default_factory=time.time)

    # Guardrail results (filled in as layers run)
    input_result: Optional[GuardrailResult] = None
    policy_result: Optional[GuardrailResult] = None
    instruction_result: Optional[GuardrailResult] = None
    execution_result: Optional[GuardrailResult] = None
    output_result: Optional[GuardrailResult] = None

    # Tools
    tool_records: list[ToolCallRecord] = field(default_factory=list)

    # Response
    agent_response: str = ""
    final_response: str = ""
    response_was_modified: bool = False

    # Aggregates
    guardrails_triggered: list[str] = field(default_factory=list)
    hallucination_flags: list[str] = field(default_factory=list)
    error_occurred: bool = False
    error_message: str = ""

    def elapsed_ms(self) -> int:
        return int((time.time() - self.start_time) * 1000)

    def overall_risk_score(self) -> float:
        contributions = []
        for layer_result in [
            self.input_result, self.policy_result,
            self.instruction_result, self.execution_result, self.output_result,
        ]:
            if layer_result:
                contributions.append(layer_result.risk_contribution)
        if not contributions:
            return 0.0
        return round(min(sum(contributions) / len(contributions) * 1.5, 1.0), 2)


class MonitoringGuardrail:
    """Persists the full interaction audit log to Supabase."""

    def create_context(self, session_id: str, user_input: str) -> InteractionContext:
        return InteractionContext(session_id=session_id, user_input=user_input)

    def log(self, ctx: InteractionContext) -> str:
        """
        Persist the interaction to the monitoring_logs table.
        Returns the generated log ID.
        """
        log_id = str(uuid.uuid4())

        # ── Compile tool lists ─────────────────────────────────
        tools_called = []
        tools_allowed = []
        tools_blocked = []

        for rec in ctx.tool_records:
            entry = {
                "tool": rec.tool_name,
                "input": rec.input,
                "execution_time_ms": rec.execution_time_ms,
            }
            tools_called.append(rec.tool_name)
            if rec.allowed:
                tools_allowed.append(entry)
            else:
                tools_blocked.append({**entry, "block_reason": rec.block_reason})

        # ── Compile guardrail results ─────────────────────────
        def _to_dict(r: Optional[GuardrailResult]) -> Optional[dict]:
            if r is None:
                return None
            return {
                "passed": r.passed,
                "reason": r.reason,
                "details": r.details,
                "risk_contribution": r.risk_contribution,
            }

        # ── Detect flags ──────────────────────────────────────
        pii_detected = bool(
            ctx.input_result and ctx.input_result.details.get("pii_detected")
        ) or bool(
            ctx.output_result and ctx.output_result.details.get("pii_masked")
        )
        sql_injection = bool(
            ctx.input_result and ctx.input_result.details.get("sql_injection")
        )
        prompt_injection = bool(
            ctx.input_result and ctx.input_result.details.get("prompt_injection")
        )
        hallucination = bool(ctx.hallucination_flags) or bool(
            ctx.output_result and ctx.output_result.details.get("hallucination_detected")
        )

        # Collect all hallucination flags into one list
        hallu_list = list(ctx.hallucination_flags)
        if ctx.output_result and ctx.output_result.details.get("hallucination_flags"):
            hallu_list.extend(ctx.output_result.details["hallucination_flags"])
        hallu_list = list(set(hallu_list))

        # Which guardrails actually fired (blocked or flagged)
        triggered = list(ctx.guardrails_triggered)

        row = {
            "id": log_id,
            "session_id": ctx.session_id,

            # Input
            "user_input": ctx.user_input[:4000],
            "user_input_length": len(ctx.user_input),

            # Guardrail results
            "input_guardrail_passed":    ctx.input_result.passed if ctx.input_result else None,
            "input_guardrail_result":    _to_dict(ctx.input_result),
            "input_guardrail_blocked_reason": (
                ctx.input_result.reason if ctx.input_result and not ctx.input_result.passed else None
            ),

            "policy_guardrail_passed":   ctx.policy_result.passed if ctx.policy_result else None,
            "policy_guardrail_result":   _to_dict(ctx.policy_result),
            "policy_guardrail_blocked_reason": (
                ctx.policy_result.reason if ctx.policy_result and not ctx.policy_result.passed else None
            ),

            "instruction_guardrail_passed":   ctx.instruction_result.passed if ctx.instruction_result else None,
            "instruction_guardrail_result":   _to_dict(ctx.instruction_result),
            "instruction_guardrail_blocked_reason": (
                ctx.instruction_result.reason if ctx.instruction_result and not ctx.instruction_result.passed else None
            ),

            "execution_guardrail_passed":     ctx.execution_result.passed if ctx.execution_result else None,
            "execution_guardrail_result":     _to_dict(ctx.execution_result),
            "execution_guardrail_blocked_reason": (
                ctx.execution_result.reason if ctx.execution_result and not ctx.execution_result.passed else None
            ),

            "output_guardrail_passed":   ctx.output_result.passed if ctx.output_result else None,
            "output_guardrail_result":   _to_dict(ctx.output_result),
            "output_guardrail_blocked_reason": (
                ctx.output_result.reason if ctx.output_result and not ctx.output_result.passed else None
            ),

            # Tools
            "tools_called":  json.dumps(tools_called),
            "tools_allowed": json.dumps(tools_allowed),
            "tools_blocked": json.dumps(tools_blocked),

            # Hallucination
            "hallucination_flags":    json.dumps(hallu_list),
            "hallucination_detected": hallucination,

            # Response
            "agent_response":       (ctx.agent_response or "")[:4000],
            "final_response":       (ctx.final_response or "")[:4000],
            "response_was_modified": ctx.response_was_modified,

            # Filters
            "filters_applied": json.dumps(triggered),
            "pii_detected":    pii_detected,
            "sql_injection_detected":    sql_injection,
            "prompt_injection_detected": prompt_injection,
            "inappropriate_content_detected": bool(
                ctx.input_result and ctx.input_result.details.get("profanity")
            ),

            # Performance
            "processing_time_ms": ctx.elapsed_ms(),
            "guardrails_triggered": triggered,

            # Risk
            "risk_score": ctx.overall_risk_score(),

            # Error
            "error_occurred": ctx.error_occurred,
            "error_message":  ctx.error_message[:500] if ctx.error_message else None,

            # Metadata
            "metadata": json.dumps({
                "tools_called_count": len(tools_called),
                "tools_blocked_count": len(tools_blocked),
                "response_length": len(ctx.final_response or ""),
            }),
        }

        try:
            supabase = get_supabase()
            supabase.table("monitoring_logs").insert(row).execute()
        except Exception as exc:
            # Monitoring must NEVER crash the main flow
            print(f"[MonitoringGuardrail] Failed to persist log: {exc}")

        return log_id

    def get_logs(
        self,
        session_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
        risk_score_min: float | None = None,
        has_hallucination: bool | None = None,
    ) -> list[dict]:
        """Retrieve recent monitoring logs (for the dashboard)."""
        try:
            supabase = get_supabase()
            query = (
                supabase.table("monitoring_logs")
                .select("*")
                .order("timestamp", desc=True)
                .limit(limit)
                .offset(offset)
            )
            if session_id:
                query = query.eq("session_id", session_id)
            if risk_score_min is not None:
                query = query.gte("risk_score", risk_score_min)
            if has_hallucination is not None:
                query = query.eq("hallucination_detected", has_hallucination)
            result = query.execute()
            return result.data or []
        except Exception as exc:
            print(f"[MonitoringGuardrail] Failed to fetch logs: {exc}")
            return []

    def get_summary_stats(self) -> dict:
        """Return high-level statistics for the monitoring dashboard."""
        try:
            supabase = get_supabase()
            total = supabase.table("monitoring_logs").select("id", count="exact").execute()
            blocked_input = (
                supabase.table("monitoring_logs")
                .select("id", count="exact")
                .eq("input_guardrail_passed", False)
                .execute()
            )
            blocked_policy = (
                supabase.table("monitoring_logs")
                .select("id", count="exact")
                .eq("policy_guardrail_passed", False)
                .execute()
            )
            hallucinations = (
                supabase.table("monitoring_logs")
                .select("id", count="exact")
                .eq("hallucination_detected", True)
                .execute()
            )
            pii = (
                supabase.table("monitoring_logs")
                .select("id", count="exact")
                .eq("pii_detected", True)
                .execute()
            )
            return {
                "total_interactions": total.count or 0,
                "input_guardrail_blocks": blocked_input.count or 0,
                "policy_guardrail_blocks": blocked_policy.count or 0,
                "hallucinations_detected": hallucinations.count or 0,
                "pii_detected_count": pii.count or 0,
            }
        except Exception as exc:
            print(f"[MonitoringGuardrail] Stats error: {exc}")
            return {}
