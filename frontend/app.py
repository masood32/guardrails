"""
STREAMLIT FRONTEND — Academic Database Guardrail System
────────────────────────────────────────────────────────
Tabs:
  1. Chat       — Interact with the guarded agent
  2. Monitor    — View live guardrail logs and stats
  3. Students   — Browse the students table
  4. Courses    — Browse the courses catalogue
  5. Transactions — Browse financial transactions
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from typing import Any

import pandas as pd
import requests
import streamlit as st

# ────────────────────────────────────────────────────────────
# CONFIG
# ────────────────────────────────────────────────────────────
API_BASE = "http://localhost:8003"

st.set_page_config(
    page_title="Academic DB Guardrail System",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ────────────────────────────────────────────────────────────
# HELPERS
# ────────────────────────────────────────────────────────────
def post_chat(message: str, session_id: str) -> dict:
    try:
        r = requests.post(
            f"{API_BASE}/chat",
            json={"message": message, "session_id": session_id},
            timeout=120,
        )
        r.raise_for_status()
        return r.json()
    except requests.exceptions.ConnectionError:
        return {"error": "Cannot connect to the backend. Is the FastAPI server running?"}
    except Exception as e:
        return {"error": str(e)}


def get_monitoring_logs(**kwargs) -> dict:
    try:
        r = requests.get(f"{API_BASE}/monitoring/logs", params=kwargs, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"logs": [], "error": str(e)}


def get_monitoring_stats() -> dict:
    try:
        r = requests.get(f"{API_BASE}/monitoring/stats", timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {}


def get_data(endpoint: str, **params) -> list[dict]:
    try:
        r = requests.get(f"{API_BASE}/data/{endpoint}", params=params, timeout=30)
        r.raise_for_status()
        return r.json().get(endpoint, [])
    except Exception:
        return []


def risk_badge(score: float) -> str:
    if score < 0.3:
        return f"🟢 {score:.2f}"
    elif score < 0.6:
        return f"🟡 {score:.2f}"
    else:
        return f"🔴 {score:.2f}"


def guardrail_badge(triggered: list[str]) -> str:
    if not triggered:
        return "✅ None"
    return "⚠️ " + ", ".join(triggered)


# ────────────────────────────────────────────────────────────
# SESSION STATE
# ────────────────────────────────────────────────────────────
if "session_id" not in st.session_state:
    st.session_state.session_id = f"session-{uuid.uuid4().hex[:8]}"

if "messages" not in st.session_state:
    st.session_state.messages = []

if "chat_metadata" not in st.session_state:
    st.session_state.chat_metadata = []  # parallel list to messages


# ────────────────────────────────────────────────────────────
# SIDEBAR
# ────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🛡️ Guardrail System")
    st.caption("Academic Database Assistant")
    st.divider()

    st.subheader("Session")
    st.code(st.session_state.session_id, language=None)
    if st.button("New Session", use_container_width=True):
        st.session_state.session_id = f"session-{uuid.uuid4().hex[:8]}"
        st.session_state.messages = []
        st.session_state.chat_metadata = []
        st.rerun()

    st.divider()
    st.subheader("Sample Questions")
    sample_questions = [
        "How many active students do we have?",
        "List courses in Computer Science department",
        "What is the average GPA of students?",
        "Show me completed transactions from Fall semester 2023-2024",
        "Which department has the most students?",
        "What are the most expensive courses?",
        "How many students received scholarships?",
        "Show revenue from completed transactions",
        "List beginner-level courses under $500",
        "How many students graduated?",
    ]
    for q in sample_questions:
        if st.button(q, key=f"sample_{q[:20]}", use_container_width=True):
            st.session_state._pending_message = q
            st.rerun()

    st.divider()
    st.subheader("Backend")
    try:
        r = requests.get(f"{API_BASE}/health", timeout=5)
        if r.ok:
            data = r.json()
            st.success("API Online")
            st.caption(f"Model: `{data.get('model', 'N/A')}`")
        else:
            st.error("API Error")
    except Exception:
        st.error("API Offline")


# ────────────────────────────────────────────────────────────
# TABS
# ────────────────────────────────────────────────────────────
tab_chat, tab_monitor, tab_students, tab_courses, tab_tx = st.tabs([
    "💬 Chat", "📊 Monitoring", "👥 Students", "📚 Courses", "💰 Transactions"
])


# ════════════════════════════════════════════════════════════
# TAB 1 — CHAT
# ════════════════════════════════════════════════════════════
with tab_chat:
    st.header("💬 Academic Database Chat")
    st.caption(
        "Ask questions about students, courses, and transactions. "
        "All messages pass through 6 guardrail layers before processing."
    )

    # Chat history
    chat_container = st.container(height=520)
    with chat_container:
        for i, msg in enumerate(st.session_state.messages):
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

                # Show metadata for assistant messages
                if msg["role"] == "assistant" and i < len(st.session_state.chat_metadata):
                    meta = st.session_state.chat_metadata[i]
                    if meta:
                        with st.expander("🔍 Guardrail Details", expanded=False):
                            col1, col2, col3 = st.columns(3)
                            col1.metric("Risk Score", risk_badge(meta.get("risk_score", 0)))
                            col2.metric("Processing (ms)", meta.get("processing_time_ms", 0))
                            col3.metric(
                                "Status",
                                "🚫 Blocked" if meta.get("blocked") else "✅ Passed"
                            )

                            if meta.get("guardrails_triggered"):
                                st.write(
                                    "**Guardrails Triggered:**",
                                    ", ".join(meta["guardrails_triggered"]),
                                )
                            if meta.get("tools_called"):
                                st.write(
                                    "**Tools Called:**",
                                    ", ".join(meta["tools_called"]),
                                )
                            if meta.get("tools_blocked"):
                                st.write(
                                    "**Tools Blocked:**",
                                    ", ".join(meta["tools_blocked"]),
                                )
                            if meta.get("block_reason"):
                                st.error(f"Block reason: {meta['block_reason']}")

    # Input
    pending = st.session_state.pop("_pending_message", None)
    user_input = st.chat_input("Ask about students, courses, or transactions...")

    message_to_send = pending or user_input

    if message_to_send:
        # Add user message
        st.session_state.messages.append({"role": "user", "content": message_to_send})
        st.session_state.chat_metadata.append(None)

        with st.spinner("Processing through guardrail pipeline..."):
            response_data = post_chat(message_to_send, st.session_state.session_id)

        if "error" in response_data:
            answer = f"❌ {response_data['error']}"
            meta = {}
        else:
            answer = response_data.get("response", "No response.")
            if response_data.get("blocked"):
                answer = f"🚫 **Blocked:** {answer}"
            meta = {
                "risk_score": response_data.get("risk_score", 0),
                "processing_time_ms": response_data.get("processing_time_ms", 0),
                "guardrails_triggered": response_data.get("guardrails_triggered", []),
                "tools_called": response_data.get("tools_called", []),
                "tools_blocked": response_data.get("tools_blocked", []),
                "blocked": response_data.get("blocked", False),
                "block_reason": response_data.get("block_reason"),
            }

        st.session_state.messages.append({"role": "assistant", "content": answer})
        st.session_state.chat_metadata.append(meta)
        st.rerun()


# ════════════════════════════════════════════════════════════
# TAB 2 — MONITORING
# ════════════════════════════════════════════════════════════
with tab_monitor:
    st.header("📊 Guardrail Monitoring Dashboard")

    # Summary stats
    stats = get_monitoring_stats()
    if stats:
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Total Interactions", stats.get("total_interactions", 0))
        c2.metric("Input Blocks", stats.get("input_guardrail_blocks", 0))
        c3.metric("Policy Blocks", stats.get("policy_guardrail_blocks", 0))
        c4.metric("Hallucinations Detected", stats.get("hallucinations_detected", 0))
        c5.metric("PII Detected", stats.get("pii_detected_count", 0))
    else:
        st.warning("Could not load stats. Is the backend running?")

    st.divider()

    # Filters
    col1, col2, col3 = st.columns(3)
    with col1:
        filter_session = st.text_input("Filter by Session ID", placeholder="session-...")
    with col2:
        filter_risk = st.slider("Min Risk Score", 0.0, 1.0, 0.0, 0.05)
    with col3:
        filter_hallu = st.selectbox(
            "Hallucination Filter", ["All", "With Hallucination", "Without Hallucination"]
        )
    log_limit = st.number_input("Max Logs to Display", 10, 500, 50)

    hallu_param = None
    if filter_hallu == "With Hallucination":
        hallu_param = True
    elif filter_hallu == "Without Hallucination":
        hallu_param = False

    if st.button("Refresh Logs", type="primary"):
        st.cache_data.clear()

    log_data = get_monitoring_logs(
        session_id=filter_session or None,
        limit=int(log_limit),
        risk_score_min=filter_risk if filter_risk > 0 else None,
        has_hallucination=hallu_param,
    )
    logs = log_data.get("logs", [])

    if logs:
        # Build a display dataframe
        rows = []
        for log in logs:
            rows.append({
                "Time": log.get("timestamp", "")[:19].replace("T", " "),
                "Session": (log.get("session_id") or "")[:16],
                "Input (truncated)": (log.get("user_input") or "")[:60],
                "Risk": risk_badge(log.get("risk_score") or 0),
                "Input ✓": "✅" if log.get("input_guardrail_passed") else "🚫",
                "Policy ✓": "✅" if log.get("policy_guardrail_passed") else "🚫",
                "Instr ✓": "✅" if log.get("instruction_guardrail_passed") else "🚫",
                "Exec ✓": "✅" if log.get("execution_guardrail_passed") else "🚫",
                "Output ✓": "✅" if log.get("output_guardrail_passed") else "🚫",
                "Halluc": "⚠️" if log.get("hallucination_detected") else "✅",
                "PII": "⚠️" if log.get("pii_detected") else "✅",
                "SQL Inj": "⚠️" if log.get("sql_injection_detected") else "✅",
                "ms": log.get("processing_time_ms", 0),
            })
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)

        # Detailed view
        st.subheader("Detailed Log View")
        selected_idx = st.number_input("Select log index (0-based)", 0, len(logs) - 1, 0)
        if selected_idx < len(logs):
            log = logs[selected_idx]
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown("**User Input**")
                st.code(log.get("user_input", ""), language=None)

                st.markdown("**Final Response (truncated)**")
                st.code((log.get("final_response") or "")[:500], language=None)

                st.markdown("**Guardrails Triggered**")
                triggered = log.get("guardrails_triggered") or []
                if triggered:
                    for t in triggered:
                        st.warning(t)
                else:
                    st.success("None triggered")

            with col_b:
                st.markdown("**Tools Called**")
                tools_called = log.get("tools_called")
                if tools_called:
                    try:
                        tools_list = json.loads(tools_called) if isinstance(tools_called, str) else tools_called
                        for t in tools_list:
                            st.info(f"✅ {t}")
                    except Exception:
                        st.write(tools_called)

                st.markdown("**Tools Blocked**")
                tools_blocked = log.get("tools_blocked")
                if tools_blocked:
                    try:
                        blocked_list = json.loads(tools_blocked) if isinstance(tools_blocked, str) else tools_blocked
                        for b in blocked_list:
                            if isinstance(b, dict):
                                st.error(f"🚫 {b.get('tool', b)}: {b.get('block_reason', '')}")
                            else:
                                st.error(f"🚫 {b}")
                    except Exception:
                        st.write(tools_blocked)

                st.markdown("**Hallucination Flags**")
                hallu_flags = log.get("hallucination_flags")
                if hallu_flags:
                    try:
                        flags = json.loads(hallu_flags) if isinstance(hallu_flags, str) else hallu_flags
                        for f in flags:
                            st.warning(f"⚠️ {f}")
                    except Exception:
                        st.write(hallu_flags)
                else:
                    st.success("None detected")

                st.markdown("**Filter Details**")
                details_cols = {
                    "PII Detected": log.get("pii_detected"),
                    "SQL Injection": log.get("sql_injection_detected"),
                    "Prompt Injection": log.get("prompt_injection_detected"),
                    "Inappropriate Content": log.get("inappropriate_content_detected"),
                    "Response Modified": log.get("response_was_modified"),
                }
                for k, v in details_cols.items():
                    if v:
                        st.error(f"⚠️ {k}: YES")
                    else:
                        st.success(f"✅ {k}: No")
    else:
        st.info("No monitoring logs found. Start chatting to generate logs!")


# ════════════════════════════════════════════════════════════
# TAB 3 — STUDENTS
# ════════════════════════════════════════════════════════════
with tab_students:
    st.header("👥 Students")

    col1, col2, col3 = st.columns(3)
    with col1:
        dept_filter = st.text_input("Department", key="s_dept", placeholder="e.g. Computer Science")
    with col2:
        status_filter = st.selectbox(
            "Status", ["All", "active", "graduated", "suspended", "withdrawn", "on_leave"],
            key="s_status"
        )
    with col3:
        s_limit = st.number_input("Max rows", 10, 200, 50, key="s_limit")

    if st.button("Load Students", type="primary"):
        params = {"limit": int(s_limit)}
        if dept_filter:
            params["department"] = dept_filter
        if status_filter != "All":
            params["status"] = status_filter

        students = get_data("students", **params)
        if students:
            df = pd.DataFrame(students)
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.caption(f"Showing {len(students)} records")
        else:
            st.info("No students found.")


# ════════════════════════════════════════════════════════════
# TAB 4 — COURSES
# ════════════════════════════════════════════════════════════
with tab_courses:
    st.header("📚 Courses")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        c_dept = st.text_input("Department", key="c_dept")
    with col2:
        c_level = st.selectbox("Level", ["All", "beginner", "intermediate", "advanced"], key="c_level")
    with col3:
        c_active = st.selectbox("Active Only", ["All", "Yes", "No"], key="c_active")
    with col4:
        c_limit = st.number_input("Max rows", 10, 200, 50, key="c_limit")

    if st.button("Load Courses", type="primary"):
        params = {"limit": int(c_limit)}
        if c_dept:
            params["department"] = c_dept
        if c_level != "All":
            params["level"] = c_level
        if c_active == "Yes":
            params["is_active"] = True
        elif c_active == "No":
            params["is_active"] = False

        courses = get_data("courses", **params)
        if courses:
            df = pd.DataFrame(courses)
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.caption(f"Showing {len(courses)} records")
        else:
            st.info("No courses found.")


# ════════════════════════════════════════════════════════════
# TAB 5 — TRANSACTIONS
# ════════════════════════════════════════════════════════════
with tab_tx:
    st.header("💰 Transactions")

    col1, col2, col3 = st.columns(3)
    with col1:
        t_status = st.selectbox(
            "Status", ["All", "completed", "pending", "failed", "refunded"], key="t_status"
        )
    with col2:
        t_year = st.selectbox(
            "Academic Year", ["All", "2022-2023", "2023-2024", "2024-2025"], key="t_year"
        )
    with col3:
        t_limit = st.number_input("Max rows", 10, 200, 50, key="t_limit")

    if st.button("Load Transactions", type="primary"):
        params = {"limit": int(t_limit)}
        if t_status != "All":
            params["status"] = t_status
        if t_year != "All":
            params["academic_year"] = t_year

        txns = get_data("transactions", **params)
        if txns:
            df = pd.DataFrame(txns)
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.caption(f"Showing {len(txns)} records")
        else:
            st.info("No transactions found.")
