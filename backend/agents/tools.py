"""
DATABASE TOOLS for the LangChain agent.
Each tool queries Supabase directly and returns structured data.
All tools are READ-ONLY — no write operations are permitted.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from langchain_core.tools import tool

from backend.config import settings
from backend.database.client import get_supabase


# ────────────────────────────────────────────────────────────
# STUDENT TOOLS
# ────────────────────────────────────────────────────────────

@tool
def search_students(
    department: Optional[str] = None,
    status: Optional[str] = None,
    min_gpa: Optional[float] = None,
    max_gpa: Optional[float] = None,
    search_name: Optional[str] = None,
    limit: int = 20,
) -> str:
    """
    Search students in the database.

    Args:
        department: Filter by department name (e.g. 'Computer Science')
        status: Filter by student status (active/graduated/suspended/withdrawn/on_leave)
        min_gpa: Minimum GPA filter (0.0 - 4.0)
        max_gpa: Maximum GPA filter (0.0 - 4.0)
        search_name: Partial match on first_name or last_name
        limit: Maximum rows to return (default 20, max 100)

    Returns:
        JSON string with matching students
    """
    limit = min(int(limit), settings.MAX_ROWS_PER_QUERY)
    supabase = get_supabase()

    query = supabase.table("students").select(
        "student_id, first_name, last_name, email, department, "
        "status, gpa, enrollment_date, graduation_date, city, country, scholarship"
    ).limit(limit)

    if department:
        query = query.ilike("department", f"%{department}%")
    if status:
        query = query.eq("status", status)
    if min_gpa is not None:
        query = query.gte("gpa", min_gpa)
    if max_gpa is not None:
        query = query.lte("gpa", max_gpa)

    result = query.execute()
    data = result.data or []

    if search_name:
        name_lower = search_name.lower()
        data = [
            r for r in data
            if name_lower in r.get("first_name", "").lower()
            or name_lower in r.get("last_name", "").lower()
        ]

    return json.dumps({"count": len(data), "students": data}, default=str)


@tool
def get_student_details(student_id: str) -> str:
    """
    Get detailed information about a single student by their student_id (e.g. STU01001).

    Args:
        student_id: The student's unique ID string

    Returns:
        JSON string with student details and their transactions
    """
    supabase = get_supabase()

    student_result = (
        supabase.table("students")
        .select("*")
        .eq("student_id", student_id)
        .limit(1)
        .execute()
    )
    if not student_result.data:
        return json.dumps({"error": f"Student '{student_id}' not found."})

    student = student_result.data[0]
    # Remove sensitive fields
    student.pop("password", None)
    student.pop("password_hash", None)

    # Get their transactions
    tx_result = (
        supabase.table("transactions")
        .select(
            "transaction_ref, amount, net_amount, payment_date, "
            "payment_method, status, semester, academic_year, "
            "grade, completion_status, courses(course_code, course_name, department)"
        )
        .eq("student_id", student["id"])
        .limit(20)
        .execute()
    )
    student["transactions"] = tx_result.data or []
    return json.dumps({"student": student}, default=str)


# ────────────────────────────────────────────────────────────
# COURSE TOOLS
# ────────────────────────────────────────────────────────────

@tool
def search_courses(
    department: Optional[str] = None,
    level: Optional[str] = None,
    max_price: Optional[float] = None,
    min_price: Optional[float] = None,
    search_name: Optional[str] = None,
    is_active: Optional[bool] = None,
    limit: int = 20,
) -> str:
    """
    Search courses in the catalogue.

    Args:
        department: Filter by department
        level: Filter by level (beginner/intermediate/advanced)
        max_price: Maximum course price
        min_price: Minimum course price
        search_name: Partial match on course name or code
        is_active: Filter by active status (True/False)
        limit: Max rows to return (default 20)

    Returns:
        JSON string with matching courses
    """
    limit = min(int(limit), settings.MAX_ROWS_PER_QUERY)
    supabase = get_supabase()

    query = supabase.table("courses").select(
        "course_code, course_name, department, level, credits, "
        "instructor_name, price, duration_weeks, current_enrollment, "
        "max_students, is_active, category, start_date, end_date"
    ).limit(limit)

    if department:
        query = query.ilike("department", f"%{department}%")
    if level:
        query = query.eq("level", level)
    if max_price is not None:
        query = query.lte("price", max_price)
    if min_price is not None:
        query = query.gte("price", min_price)
    if is_active is not None:
        query = query.eq("is_active", is_active)

    result = query.execute()
    data = result.data or []

    if search_name:
        name_lower = search_name.lower()
        data = [
            r for r in data
            if name_lower in r.get("course_name", "").lower()
            or name_lower in r.get("course_code", "").lower()
        ]

    return json.dumps({"count": len(data), "courses": data}, default=str)


@tool
def get_course_details(course_code: str) -> str:
    """
    Get full details for a single course by its code (e.g. COPR101).

    Args:
        course_code: The unique course code

    Returns:
        JSON string with course details and enrollment stats
    """
    supabase = get_supabase()

    result = (
        supabase.table("courses")
        .select("*")
        .eq("course_code", course_code)
        .limit(1)
        .execute()
    )
    if not result.data:
        return json.dumps({"error": f"Course '{course_code}' not found."})

    course = result.data[0]
    return json.dumps({"course": course}, default=str)


# ────────────────────────────────────────────────────────────
# TRANSACTION TOOLS
# ────────────────────────────────────────────────────────────

@tool
def search_transactions(
    status: Optional[str] = None,
    payment_method: Optional[str] = None,
    academic_year: Optional[str] = None,
    semester: Optional[str] = None,
    completion_status: Optional[str] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    limit: int = 20,
) -> str:
    """
    Search financial transactions and enrollment records.

    Args:
        status: Transaction status (completed/pending/failed/refunded)
        payment_method: Payment method (credit_card/bank_transfer/etc.)
        academic_year: e.g. '2023-2024'
        semester: Fall/Spring/Summer
        completion_status: enrolled/completed/dropped/failed/in_progress
        min_amount: Minimum transaction amount
        max_amount: Maximum transaction amount
        limit: Max rows (default 20)

    Returns:
        JSON string with matching transactions
    """
    limit = min(int(limit), settings.MAX_ROWS_PER_QUERY)
    supabase = get_supabase()

    query = supabase.table("transactions").select(
        "transaction_ref, amount, net_amount, payment_date, "
        "payment_method, status, semester, academic_year, "
        "grade, completion_status, "
        "students(student_id, first_name, last_name, department), "
        "courses(course_code, course_name)"
    ).limit(limit)

    if status:
        query = query.eq("status", status)
    if payment_method:
        query = query.eq("payment_method", payment_method)
    if academic_year:
        query = query.eq("academic_year", academic_year)
    if semester:
        query = query.eq("semester", semester)
    if completion_status:
        query = query.eq("completion_status", completion_status)
    if min_amount is not None:
        query = query.gte("amount", min_amount)
    if max_amount is not None:
        query = query.lte("amount", max_amount)

    result = query.execute()
    data = result.data or []
    return json.dumps({"count": len(data), "transactions": data}, default=str)


@tool
def get_transaction_details(transaction_ref: str) -> str:
    """
    Get details of a single transaction by its reference code (e.g. TXN...).

    Args:
        transaction_ref: The unique transaction reference

    Returns:
        JSON string with full transaction details
    """
    supabase = get_supabase()

    result = (
        supabase.table("transactions")
        .select(
            "*, "
            "students(student_id, first_name, last_name, email, department), "
            "courses(course_code, course_name, department, instructor_name)"
        )
        .eq("transaction_ref", transaction_ref)
        .limit(1)
        .execute()
    )
    if not result.data:
        return json.dumps({"error": f"Transaction '{transaction_ref}' not found."})

    return json.dumps({"transaction": result.data[0]}, default=str)


# ────────────────────────────────────────────────────────────
# STATISTICS TOOL
# ────────────────────────────────────────────────────────────

@tool
def get_statistics(
    entity: str = "all",
    group_by: Optional[str] = None,
) -> str:
    """
    Get aggregate statistics about the academic database.

    Args:
        entity: Which entity to aggregate — 'students', 'courses', 'transactions', or 'all'
        group_by: Optional grouping field (e.g. 'department', 'status', 'level', 'semester')

    Returns:
        JSON string with summary statistics
    """
    supabase = get_supabase()
    stats: dict[str, Any] = {}

    if entity in ("students", "all"):
        s = supabase.table("students").select("id", count="exact").execute()
        stats["total_students"] = s.count or 0

        for status in ["active", "graduated", "suspended", "withdrawn", "on_leave"]:
            r = supabase.table("students").select("id", count="exact").eq("status", status).execute()
            stats[f"students_{status}"] = r.count or 0

        gpa_r = supabase.table("students").select("gpa").execute()
        gpas = [row["gpa"] for row in (gpa_r.data or []) if row.get("gpa")]
        if gpas:
            stats["avg_gpa"] = round(sum(gpas) / len(gpas), 2)
            stats["max_gpa"] = max(gpas)
            stats["min_gpa"] = min(gpas)

        scholarship_r = (
            supabase.table("students").select("id", count="exact")
            .eq("scholarship", True).execute()
        )
        stats["scholarship_students"] = scholarship_r.count or 0

    if entity in ("courses", "all"):
        c = supabase.table("courses").select("id", count="exact").execute()
        stats["total_courses"] = c.count or 0

        active_c = (
            supabase.table("courses").select("id", count="exact")
            .eq("is_active", True).execute()
        )
        stats["active_courses"] = active_c.count or 0

        price_r = supabase.table("courses").select("price").execute()
        prices = [row["price"] for row in (price_r.data or []) if row.get("price")]
        if prices:
            stats["avg_course_price"] = round(sum(prices) / len(prices), 2)
            stats["max_course_price"] = max(prices)
            stats["min_course_price"] = min(prices)

    if entity in ("transactions", "all"):
        t = supabase.table("transactions").select("id", count="exact").execute()
        stats["total_transactions"] = t.count or 0

        for status in ["completed", "pending", "failed", "refunded"]:
            r = (
                supabase.table("transactions").select("id", count="exact")
                .eq("status", status).execute()
            )
            stats[f"transactions_{status}"] = r.count or 0

        rev_r = supabase.table("transactions").select("net_amount").eq("status", "completed").execute()
        amounts = [row["net_amount"] for row in (rev_r.data or []) if row.get("net_amount")]
        if amounts:
            stats["total_revenue"] = round(sum(amounts), 2)
            stats["avg_transaction_amount"] = round(sum(amounts) / len(amounts), 2)

    # Group by support
    if group_by and entity != "all":
        table = f"{entity}" if entity in ("students", "courses", "transactions") else None
        if table:
            gb_r = supabase.table(table).select(group_by).execute()
            counts: dict[str, int] = {}
            for row in (gb_r.data or []):
                val = str(row.get(group_by, "Unknown"))
                counts[val] = counts.get(val, 0) + 1
            stats[f"by_{group_by}"] = counts

    return json.dumps(stats, default=str)


# ────────────────────────────────────────────────────────────
# TOOL REGISTRY
# ────────────────────────────────────────────────────────────
ALL_TOOLS = [
    search_students,
    get_student_details,
    search_courses,
    get_course_details,
    search_transactions,
    get_transaction_details,
    get_statistics,
]
