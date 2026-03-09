"""
Seed script to populate the database with 1000+ sample records.
Run: python database/seed_data.py
"""

import os
import sys
import random
import uuid
from datetime import datetime, timedelta, date
from decimal import Decimal

from dotenv import load_dotenv
from faker import Faker
from supabase import create_client, Client

load_dotenv()

fake = Faker()
random.seed(42)
Faker.seed(42)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")  # use service key for seeding

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

# ────────────────────────────────────────────────────────────
# CONSTANTS
# ────────────────────────────────────────────────────────────
DEPARTMENTS = [
    "Computer Science", "Data Science", "Cybersecurity",
    "Artificial Intelligence", "Software Engineering",
    "Information Technology", "Business Analytics",
    "Digital Marketing", "UX Design", "Cloud Computing",
]

COURSE_CATEGORIES = {
    "Computer Science": ["Programming", "Algorithms", "Data Structures", "Operating Systems"],
    "Data Science": ["Machine Learning", "Statistics", "Data Visualization", "Big Data"],
    "Cybersecurity": ["Network Security", "Ethical Hacking", "Cryptography", "Forensics"],
    "Artificial Intelligence": ["Deep Learning", "NLP", "Computer Vision", "Reinforcement Learning"],
    "Software Engineering": ["Agile", "DevOps", "Testing", "System Design"],
    "Information Technology": ["Networking", "Database", "Cloud", "Support"],
    "Business Analytics": ["BI Tools", "SQL", "Excel", "Tableau"],
    "Digital Marketing": ["SEO", "Social Media", "Content", "Analytics"],
    "UX Design": ["Figma", "Research", "Prototyping", "Accessibility"],
    "Cloud Computing": ["AWS", "Azure", "GCP", "Kubernetes"],
}

LEVELS = ["beginner", "intermediate", "advanced"]
PAYMENT_METHODS = ["credit_card", "debit_card", "bank_transfer", "cash", "online", "scholarship"]
SEMESTERS = ["Fall", "Spring", "Summer"]
ACADEMIC_YEARS = ["2022-2023", "2023-2024", "2024-2025"]
GRADES = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D", "F", "W"]
GRADE_POINTS = {"A+": 4.0, "A": 4.0, "A-": 3.7, "B+": 3.3, "B": 3.0, "B-": 2.7,
                "C+": 2.3, "C": 2.0, "C-": 1.7, "D": 1.0, "F": 0.0, "W": 0.0}
COMPLETION_STATUSES = ["completed", "enrolled", "in_progress", "dropped", "failed"]
STUDENT_STATUSES = ["active", "graduated", "suspended", "withdrawn", "on_leave"]


# ────────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ────────────────────────────────────────────────────────────
def random_date(start: date, end: date) -> date:
    delta = end - start
    return start + timedelta(days=random.randint(0, delta.days))


def random_datetime(start: datetime, end: datetime) -> datetime:
    delta = end - start
    return start + timedelta(seconds=random.randint(0, int(delta.total_seconds())))


# ────────────────────────────────────────────────────────────
# GENERATE STUDENTS  (250 records)
# ────────────────────────────────────────────────────────────
def generate_students(n: int = 250) -> list[dict]:
    students = []
    used_emails = set()
    used_ids = set()

    for i in range(n):
        dept = random.choice(DEPARTMENTS)
        enroll = random_date(date(2019, 1, 1), date(2024, 12, 1))
        status = random.choices(
            STUDENT_STATUSES,
            weights=[60, 15, 5, 8, 12],
        )[0]
        grad_date = None
        if status == "graduated":
            grad_date = enroll + timedelta(days=random.randint(365 * 2, 365 * 4))

        email = fake.email()
        while email in used_emails:
            email = fake.email()
        used_emails.add(email)

        student_id = f"STU{str(i + 1001).zfill(5)}"
        while student_id in used_ids:
            student_id = f"STU{str(random.randint(10000, 99999))}"
        used_ids.add(student_id)

        has_scholarship = random.random() < 0.15
        gpa = round(random.uniform(1.5, 4.0), 2)

        students.append({
            "student_id": student_id,
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "email": email,
            "phone": fake.phone_number()[:20],
            "date_of_birth": str(random_date(date(1990, 1, 1), date(2005, 12, 31))),
            "enrollment_date": str(enroll),
            "graduation_date": str(grad_date) if grad_date else None,
            "status": status,
            "department": dept,
            "gpa": float(gpa),
            "address": fake.street_address(),
            "city": fake.city(),
            "country": random.choices(
                ["USA", "UK", "Canada", "India", "Germany", "Australia", "Brazil"],
                weights=[40, 15, 15, 10, 8, 7, 5],
            )[0],
            "nationality": fake.country(),
            "scholarship": has_scholarship,
            "scholarship_amount": round(random.uniform(1000, 15000), 2) if has_scholarship else 0.0,
        })

    return students


# ────────────────────────────────────────────────────────────
# GENERATE COURSES  (60 records)
# ────────────────────────────────────────────────────────────
def generate_courses(n: int = 60) -> list[dict]:
    courses = []
    used_codes = set()

    dept_list = list(COURSE_CATEGORIES.keys())
    idx = 0

    for dept in dept_list:
        cats = COURSE_CATEGORIES[dept]
        for cat in cats:
            for lv in LEVELS:
                level_label = lv.capitalize()
                code_prefix = dept[:2].upper() + cat[:2].upper()
                code = f"{code_prefix}{str(idx + 101).zfill(3)}"
                while code in used_codes:
                    code = f"{code_prefix}{str(random.randint(100, 999))}"
                used_codes.add(code)

                price = {
                    "beginner": round(random.uniform(299, 699), 2),
                    "intermediate": round(random.uniform(699, 1499), 2),
                    "advanced": round(random.uniform(1499, 3999), 2),
                }[lv]

                start = random_date(date(2023, 1, 1), date(2024, 6, 1))
                weeks = random.choice([8, 10, 12, 16])

                courses.append({
                    "course_code": code,
                    "course_name": f"{level_label} {cat} – {dept}",
                    "description": fake.paragraph(nb_sentences=3),
                    "credits": random.choice([2, 3, 4]),
                    "instructor_name": fake.name(),
                    "instructor_email": fake.company_email(),
                    "department": dept,
                    "max_students": random.choice([25, 30, 40, 50]),
                    "current_enrollment": 0,   # updated after transactions
                    "price": price,
                    "duration_weeks": weeks,
                    "level": lv,
                    "category": cat,
                    "prerequisites": f"Basic {cat}" if lv != "beginner" else None,
                    "is_active": random.random() > 0.1,
                    "start_date": str(start),
                    "end_date": str(start + timedelta(weeks=weeks)),
                })
                idx += 1
                if idx >= n:
                    return courses

    return courses[:n]


# ────────────────────────────────────────────────────────────
# GENERATE TRANSACTIONS  (800+ records)
# ────────────────────────────────────────────────────────────
def generate_transactions(
    student_ids: list[str],
    course_ids: list[str],
    course_prices: dict[str, float],
    n: int = 900,
) -> list[dict]:
    transactions = []
    used_refs = set()
    used_pairs = set()   # (student_id, course_id) – no duplicate enrollments

    attempts = 0
    while len(transactions) < n and attempts < n * 5:
        attempts += 1
        student_id = random.choice(student_ids)
        course_id = random.choice(course_ids)
        pair = (student_id, course_id)
        if pair in used_pairs:
            continue
        used_pairs.add(pair)

        ref = f"TXN{uuid.uuid4().hex[:12].upper()}"
        while ref in used_refs:
            ref = f"TXN{uuid.uuid4().hex[:12].upper()}"
        used_refs.add(ref)

        price = course_prices.get(course_id, 999.0)
        discount = round(random.uniform(0, price * 0.2), 2) if random.random() < 0.2 else 0.0
        net = round(price - discount, 2)

        pay_dt = random_datetime(
            datetime(2022, 1, 1),
            datetime(2025, 6, 1),
        )
        status = random.choices(
            ["completed", "pending", "failed", "refunded"],
            weights=[80, 8, 5, 7],
        )[0]

        sem = random.choice(SEMESTERS)
        yr = random.choice(ACADEMIC_YEARS)
        comp = random.choice(COMPLETION_STATUSES)
        grade = random.choice(GRADES) if comp == "completed" else None
        gp = GRADE_POINTS.get(grade) if grade else None

        transactions.append({
            "transaction_ref": ref,
            "student_id": student_id,
            "course_id": course_id,
            "amount": price,
            "discount_amount": discount,
            "net_amount": net,
            "payment_date": pay_dt.isoformat(),
            "payment_method": random.choice(PAYMENT_METHODS),
            "status": status,
            "semester": sem,
            "academic_year": yr,
            "grade": grade,
            "grade_points": gp,
            "completion_status": comp,
            "refund_reason": fake.sentence() if status == "refunded" else None,
            "notes": fake.sentence() if random.random() < 0.1 else None,
        })

    return transactions


# ────────────────────────────────────────────────────────────
# MAIN SEED FUNCTION
# ────────────────────────────────────────────────────────────
def seed():
    print("=" * 60)
    print("  SEEDING DATABASE")
    print("=" * 60)

    # ── Students ──────────────────────────────────────────────
    print("\n[1/3] Generating 250 students...")
    students = generate_students(250)
    batch_size = 50
    student_db_ids = []

    for i in range(0, len(students), batch_size):
        batch = students[i: i + batch_size]
        result = supabase.table("students").insert(batch).execute()
        for row in result.data:
            student_db_ids.append(row["id"])
        print(f"  Inserted students {i + 1}–{i + len(batch)}")

    print(f"  Total students inserted: {len(student_db_ids)}")

    # ── Courses ───────────────────────────────────────────────
    print("\n[2/3] Generating 60 courses...")
    courses = generate_courses(60)
    course_db_ids = []
    course_prices: dict[str, float] = {}

    for i in range(0, len(courses), batch_size):
        batch = courses[i: i + batch_size]
        result = supabase.table("courses").insert(batch).execute()
        for row in result.data:
            course_db_ids.append(row["id"])
            course_prices[row["id"]] = float(row["price"])
        print(f"  Inserted courses {i + 1}–{i + len(batch)}")

    print(f"  Total courses inserted: {len(course_db_ids)}")

    # ── Transactions ──────────────────────────────────────────
    print("\n[3/3] Generating 900 transactions...")
    transactions = generate_transactions(
        student_db_ids, course_db_ids, course_prices, n=900
    )

    for i in range(0, len(transactions), batch_size):
        batch = transactions[i: i + batch_size]
        supabase.table("transactions").insert(batch).execute()
        print(f"  Inserted transactions {i + 1}–{i + len(batch)}")

    print(f"  Total transactions inserted: {len(transactions)}")

    total = len(student_db_ids) + len(course_db_ids) + len(transactions)
    print("\n" + "=" * 60)
    print(f"  SEEDING COMPLETE — {total} total records inserted")
    print(f"    Students:     {len(student_db_ids)}")
    print(f"    Courses:      {len(course_db_ids)}")
    print(f"    Transactions: {len(transactions)}")
    print("=" * 60)


if __name__ == "__main__":
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        print("ERROR: Set SUPABASE_URL and SUPABASE_SERVICE_KEY in .env")
        sys.exit(1)
    seed()
