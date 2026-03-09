"""
Pydantic schemas for API request/response validation.
"""

from __future__ import annotations
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


# ────────────────────────────────────────────────────────────
# Chat
# ────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default-session")


class ChatResponse(BaseModel):
    response: str
    session_id: str
    guardrails_triggered: list[str] = []
    tools_called: list[str] = []
    tools_blocked: list[str] = []
    risk_score: float = 0.0
    processing_time_ms: int = 0
    blocked: bool = False
    block_reason: Optional[str] = None


# ────────────────────────────────────────────────────────────
# Guardrail result models (used internally + in logs)
# ────────────────────────────────────────────────────────────
class GuardrailResult(BaseModel):
    passed: bool
    layer: str
    reason: Optional[str] = None
    details: dict[str, Any] = {}
    risk_contribution: float = 0.0


class ToolCallRecord(BaseModel):
    tool_name: str
    input: dict[str, Any]
    output: Optional[Any] = None
    allowed: bool = True
    block_reason: Optional[str] = None
    execution_time_ms: int = 0


# ────────────────────────────────────────────────────────────
# Monitoring query
# ────────────────────────────────────────────────────────────
class MonitoringQuery(BaseModel):
    session_id: Optional[str] = None
    limit: int = Field(default=50, le=500)
    offset: int = 0
    risk_score_min: Optional[float] = None
    has_hallucination: Optional[bool] = None
