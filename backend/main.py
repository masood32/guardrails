"""
FastAPI Backend — entry point.

Endpoints:
  POST /chat              — main chat endpoint
  GET  /health            — health check
  GET  /monitoring/logs   — paginated monitoring log viewer
  GET  /monitoring/stats  — summary statistics
  GET  /data/students     — direct student query
  GET  /data/courses      — direct course query
  GET  /data/transactions — direct transaction query
"""

from __future__ import annotations

import time
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.agents.database_agent import DatabaseAgent
from backend.guardrails.monitoring_guardrail import MonitoringGuardrail
from backend.database.client import get_supabase
from backend.models.schemas import ChatRequest, ChatResponse, MonitoringQuery
from backend.config import settings

app = FastAPI(
    title="Academic Database Guardrail API",
    description=(
        "An agentic system with 6-layer guardrails for querying "
        "academic student, course, and transaction data."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Singletons initialised once at startup
_agent: DatabaseAgent | None = None
_monitor: MonitoringGuardrail | None = None


def get_agent() -> DatabaseAgent:
    global _agent
    if _agent is None:
        _agent = DatabaseAgent()
    return _agent


def get_monitor() -> MonitoringGuardrail:
    global _monitor
    if _monitor is None:
        _monitor = MonitoringGuardrail()
    return _monitor


# ────────────────────────────────────────────────────────────
# HEALTH
# ────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "model": settings.EURI_MODEL,
        "euri_base_url": settings.EURI_BASE_URL,
    }


# ────────────────────────────────────────────────────────────
# CHAT
# ────────────────────────────────────────────────────────────
@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """
    Main chat endpoint.

    Passes the user message through all 6 guardrail layers,
    runs the LangChain agent, and returns the validated response.
    """
    agent = get_agent()
    try:
        response = agent.chat(
            message=request.message,
            session_id=request.session_id,
        )
        return response
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ────────────────────────────────────────────────────────────
# MONITORING
# ────────────────────────────────────────────────────────────
@app.get("/monitoring/logs")
def get_monitoring_logs(
    session_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    risk_score_min: Optional[float] = Query(None, ge=0.0, le=1.0),
    has_hallucination: Optional[bool] = Query(None),
):
    """Retrieve monitoring logs with optional filters."""
    monitor = get_monitor()
    logs = monitor.get_logs(
        session_id=session_id,
        limit=limit,
        offset=offset,
        risk_score_min=risk_score_min,
        has_hallucination=has_hallucination,
    )
    return {"logs": logs, "count": len(logs)}


@app.get("/monitoring/stats")
def get_monitoring_stats():
    """Return aggregated monitoring statistics."""
    monitor = get_monitor()
    return monitor.get_summary_stats()


# ────────────────────────────────────────────────────────────
# DIRECT DATA ENDPOINTS (no agent, for the dashboard)
# ────────────────────────────────────────────────────────────
@app.get("/data/students")
def list_students(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    department: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    supabase = get_supabase()
    query = (
        supabase.table("students")
        .select(
            "student_id, first_name, last_name, email, department, "
            "status, gpa, enrollment_date, city, country, scholarship"
        )
        .limit(limit)
        .offset(offset)
    )
    if department:
        query = query.ilike("department", f"%{department}%")
    if status:
        query = query.eq("status", status)
    result = query.execute()
    return {"students": result.data or [], "count": len(result.data or [])}


@app.get("/data/courses")
def list_courses(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    department: Optional[str] = Query(None),
    level: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
):
    supabase = get_supabase()
    query = (
        supabase.table("courses")
        .select(
            "course_code, course_name, department, level, credits, "
            "instructor_name, price, duration_weeks, current_enrollment, "
            "max_students, is_active, category"
        )
        .limit(limit)
        .offset(offset)
    )
    if department:
        query = query.ilike("department", f"%{department}%")
    if level:
        query = query.eq("level", level)
    if is_active is not None:
        query = query.eq("is_active", is_active)
    result = query.execute()
    return {"courses": result.data or [], "count": len(result.data or [])}


@app.get("/data/transactions")
def list_transactions(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None),
    academic_year: Optional[str] = Query(None),
):
    supabase = get_supabase()
    query = (
        supabase.table("transactions")
        .select(
            "transaction_ref, amount, net_amount, payment_date, "
            "payment_method, status, semester, academic_year, "
            "grade, completion_status"
        )
        .order("payment_date", desc=True)
        .limit(limit)
        .offset(offset)
    )
    if status:
        query = query.eq("status", status)
    if academic_year:
        query = query.eq("academic_year", academic_year)
    result = query.execute()
    return {"transactions": result.data or [], "count": len(result.data or [])}
