-- ============================================================
-- GUARDRAIL SYSTEM - DATABASE SCHEMA
-- Run this in your Supabase SQL editor
-- ============================================================

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- STUDENTS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS students (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id VARCHAR(20) UNIQUE NOT NULL,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    phone VARCHAR(20),
    date_of_birth DATE,
    enrollment_date DATE NOT NULL,
    graduation_date DATE,
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'graduated', 'suspended', 'withdrawn', 'on_leave')),
    department VARCHAR(100),
    gpa DECIMAL(3,2) CHECK (gpa >= 0.0 AND gpa <= 4.0),
    address TEXT,
    city VARCHAR(100),
    country VARCHAR(100) DEFAULT 'USA',
    nationality VARCHAR(100),
    scholarship BOOLEAN DEFAULT FALSE,
    scholarship_amount DECIMAL(10,2) DEFAULT 0.00,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- COURSES TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS courses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    course_code VARCHAR(20) UNIQUE NOT NULL,
    course_name VARCHAR(255) NOT NULL,
    description TEXT,
    credits INTEGER NOT NULL CHECK (credits > 0),
    instructor_name VARCHAR(100),
    instructor_email VARCHAR(255),
    department VARCHAR(100),
    max_students INTEGER DEFAULT 30,
    current_enrollment INTEGER DEFAULT 0,
    price DECIMAL(10,2) NOT NULL CHECK (price >= 0),
    duration_weeks INTEGER,
    level VARCHAR(20) DEFAULT 'intermediate' CHECK (level IN ('beginner', 'intermediate', 'advanced')),
    category VARCHAR(100),
    prerequisites TEXT,
    syllabus_url TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    start_date DATE,
    end_date DATE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- TRANSACTIONS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    transaction_ref VARCHAR(50) UNIQUE NOT NULL,
    student_id UUID REFERENCES students(id) ON DELETE SET NULL,
    course_id UUID REFERENCES courses(id) ON DELETE SET NULL,
    amount DECIMAL(10,2) NOT NULL CHECK (amount >= 0),
    discount_amount DECIMAL(10,2) DEFAULT 0.00,
    net_amount DECIMAL(10,2),
    payment_date TIMESTAMPTZ NOT NULL,
    payment_method VARCHAR(50) CHECK (payment_method IN ('credit_card', 'debit_card', 'bank_transfer', 'cash', 'online', 'scholarship', 'installment')),
    status VARCHAR(20) DEFAULT 'completed' CHECK (status IN ('completed', 'pending', 'failed', 'refunded', 'partial')),
    semester VARCHAR(20),
    academic_year VARCHAR(10),
    grade VARCHAR(5),
    grade_points DECIMAL(3,2),
    completion_status VARCHAR(20) DEFAULT 'enrolled' CHECK (completion_status IN ('enrolled', 'completed', 'dropped', 'failed', 'in_progress')),
    refund_reason TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- MONITORING LOGS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS monitoring_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id VARCHAR(100) NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT NOW(),

    -- User Input
    user_input TEXT,
    user_input_length INTEGER,

    -- Guardrail Results (each layer logs its outcome)
    input_guardrail_passed BOOLEAN,
    input_guardrail_result JSONB,
    input_guardrail_blocked_reason TEXT,

    policy_guardrail_passed BOOLEAN,
    policy_guardrail_result JSONB,
    policy_guardrail_blocked_reason TEXT,

    instruction_guardrail_passed BOOLEAN,
    instruction_guardrail_result JSONB,
    instruction_guardrail_blocked_reason TEXT,

    execution_guardrail_passed BOOLEAN,
    execution_guardrail_result JSONB,
    execution_guardrail_blocked_reason TEXT,

    output_guardrail_passed BOOLEAN,
    output_guardrail_result JSONB,
    output_guardrail_blocked_reason TEXT,

    -- Tools
    tools_called JSONB,           -- list of tools that were called
    tools_allowed JSONB,          -- tools that passed execution guardrail
    tools_blocked JSONB,          -- tools that were blocked

    -- Hallucination Detection
    hallucination_flags JSONB,    -- detected hallucinations
    hallucination_detected BOOLEAN DEFAULT FALSE,

    -- Agent Behavior
    agent_response TEXT,          -- raw agent response
    final_response TEXT,          -- response after output guardrail
    response_was_modified BOOLEAN DEFAULT FALSE,

    -- Filters Applied
    filters_applied JSONB,        -- list of filters that ran
    pii_detected BOOLEAN DEFAULT FALSE,
    sql_injection_detected BOOLEAN DEFAULT FALSE,
    prompt_injection_detected BOOLEAN DEFAULT FALSE,
    inappropriate_content_detected BOOLEAN DEFAULT FALSE,

    -- Performance
    processing_time_ms INTEGER,
    guardrails_triggered TEXT[],  -- which guardrails actually fired

    -- Risk
    risk_score DECIMAL(3,2),      -- 0.0 to 1.0

    -- Extra
    metadata JSONB,               -- any additional context
    error_occurred BOOLEAN DEFAULT FALSE,
    error_message TEXT,

    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- INDEXES FOR PERFORMANCE
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_students_status ON students(status);
CREATE INDEX IF NOT EXISTS idx_students_department ON students(department);
CREATE INDEX IF NOT EXISTS idx_students_email ON students(email);
CREATE INDEX IF NOT EXISTS idx_students_student_id ON students(student_id);

CREATE INDEX IF NOT EXISTS idx_courses_department ON courses(department);
CREATE INDEX IF NOT EXISTS idx_courses_level ON courses(level);
CREATE INDEX IF NOT EXISTS idx_courses_is_active ON courses(is_active);
CREATE INDEX IF NOT EXISTS idx_courses_code ON courses(course_code);

CREATE INDEX IF NOT EXISTS idx_transactions_student_id ON transactions(student_id);
CREATE INDEX IF NOT EXISTS idx_transactions_course_id ON transactions(course_id);
CREATE INDEX IF NOT EXISTS idx_transactions_status ON transactions(status);
CREATE INDEX IF NOT EXISTS idx_transactions_payment_date ON transactions(payment_date);
CREATE INDEX IF NOT EXISTS idx_transactions_academic_year ON transactions(academic_year);

CREATE INDEX IF NOT EXISTS idx_monitoring_session_id ON monitoring_logs(session_id);
CREATE INDEX IF NOT EXISTS idx_monitoring_timestamp ON monitoring_logs(timestamp);
CREATE INDEX IF NOT EXISTS idx_monitoring_risk_score ON monitoring_logs(risk_score);

-- ============================================================
-- UPDATED_AT TRIGGER
-- ============================================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE OR REPLACE TRIGGER update_students_updated_at
    BEFORE UPDATE ON students
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE OR REPLACE TRIGGER update_courses_updated_at
    BEFORE UPDATE ON courses
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE OR REPLACE TRIGGER update_transactions_updated_at
    BEFORE UPDATE ON transactions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
