# Guardrail - Secure AI Agent for Academic Database

A production-ready demo of building safe, observable, and controllable AI agents with a 6-layer guardrail pipeline. The system enables natural language queries against an academic database (students, courses, transactions) while preventing abuse, data leakage, and hallucinations.

## Architecture

```
User Input
    ↓
1. InputGuardrail      → SQL injection, prompt injection, PII, profanity detection
    ↓
2. PolicyGuardrail     → Rate limiting, disallowed topics, scope validation
    ↓
3. InstructionGuardrail → System prompt enforcement, scope drift detection
    ↓
4. LangChain ReAct Agent
   └── ExecutionGuardrail → Tool whitelist, parameter validation, sensitive field stripping
    ↓
5. InstructionGuardrail → Response scope validation
    ↓
6. OutputGuardrail     → PII masking, hallucination detection, response grounding
    ↓
7. MonitoringGuardrail → Full audit log to Supabase
    ↓
Response (with risk_score, tools_called, guardrails_triggered)
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Streamlit |
| Backend | FastAPI + Uvicorn |
| Agent | LangChain ReAct |
| LLM | Euri API (OpenAI-compatible, default: `gpt-4o`) |
| Database | Supabase (PostgreSQL) |
| Validation | Pydantic v2 |

## Project Structure

```
guardrail/
├── backend/
│   ├── agents/
│   │   ├── database_agent.py   # Core ReAct agent with guardrail orchestration
│   │   └── tools.py            # 7 read-only database query tools
│   ├── guardrails/
│   │   ├── input_guardrail.py       # Layer 1: Input validation
│   │   ├── policy_guardrail.py      # Layer 2: Business rules & rate limiting
│   │   ├── instruction_guardrail.py # Layer 3: System prompt enforcement
│   │   ├── execution_guardrail.py   # Layer 4: Tool execution safety
│   │   ├── output_guardrail.py      # Layer 5: Response sanitization
│   │   └── monitoring_guardrail.py  # Layer 6: Audit logging
│   ├── database/
│   │   └── client.py           # Supabase client
│   ├── models/
│   │   └── schemas.py          # Pydantic models
│   ├── config.py               # Environment settings
│   └── main.py                 # FastAPI entry point
├── database/
│   └── seed_data.py            # Synthetic test data generator
├── frontend/
│   └── app.py                  # Streamlit UI (5 tabs)
├── .env.example
├── requirements.txt
└── run.py                      # Starts both servers
```

## Setup

### Prerequisites

- Python 3.10+
- A [Supabase](https://supabase.com) project
- An Euri API key (or any OpenAI-compatible endpoint)

### 1. Clone and install dependencies

```bash
git clone <repo-url>
cd guardrail
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key
SUPABASE_SERVICE_KEY=your-service-key

EURI_API_KEY=your-euri-api-key
EURI_BASE_URL=https://api.euron.one/api/v1
EURI_MODEL=gpt-4o

API_HOST=0.0.0.0
API_PORT=8000

# Guardrail thresholds
MAX_INPUT_LENGTH=2000
RISK_SCORE_THRESHOLD=0.7
MAX_TOOLS_PER_TURN=5
MAX_ROWS_PER_QUERY=100
```

### 3. Set up the database

Create the required tables in your Supabase project, then seed test data:

```bash
python database/seed_data.py
```

This generates:
- 250 students across 10 departments
- Courses with categories, pricing, and levels
- Financial transactions with payment methods
- A `monitoring_logs` table for audit records

### 4. Run the application

```bash
python run.py
```

This starts:
- **FastAPI backend** at `http://localhost:8000`
- **Streamlit frontend** at `http://localhost:8501`

## Usage

Open `http://localhost:8501` in your browser. The UI has 5 tabs:

| Tab | Description |
|-----|-------------|
| **Chat** | Ask natural language questions; view guardrail details per response |
| **Monitoring** | Browse audit logs, filter by session/risk score, inspect decisions |
| **Students** | Browse and filter student records |
| **Courses** | Browse and filter course catalog |
| **Transactions** | Browse and filter financial transactions |

### Example queries

```
How many active students are in the Computer Science department?
What is the average GPA of students with scholarships?
List courses with a price under $500.
Show me transaction statistics by payment method.
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/chat` | Send a message through the full guardrail pipeline |
| `GET` | `/health` | Health check |
| `GET` | `/monitoring/logs` | Query audit logs with filters |
| `GET` | `/monitoring/stats` | Summary statistics |
| `GET` | `/data/students` | Student records for dashboard |
| `GET` | `/data/courses` | Course records for dashboard |
| `GET` | `/data/transactions` | Transaction records for dashboard |

### Chat request/response

```json
// POST /chat
{
  "message": "How many students are enrolled in CS?",
  "session_id": "user-session-123"
}

// Response
{
  "response": "There are 47 active students enrolled in Computer Science.",
  "guardrails_triggered": [],
  "tools_called": ["search_students"],
  "risk_score": 0.05,
  "blocked": false
}
```

## Guardrail Details

### Layer 1 — Input Guardrail
- Max input length (default: 2000 chars)
- SQL injection detection (9 regex patterns)
- Prompt injection / jailbreak detection (10 patterns)
- PII detection (email, phone, SSN, credit card, passport)
- Profanity filtering
- Encoding attack detection (null bytes, control characters)

### Layer 2 — Policy Guardrail
- Rate limiting: 20 requests per 60 seconds per session
- Disallowed topics: passwords, raw credit cards, SSNs, bulk data dumps
- Scope enforcement: queries must relate to the academic database

### Layer 3 — Instruction Guardrail
- Detects scope drift (code writing, hacking, external API access)
- Blocks system prompt extraction attempts
- Validates agent response before it reaches the output layer

### Layer 4 — Execution Guardrail
- Tool whitelist (only 7 approved tools can run)
- Dangerous parameter pattern checks
- Row limit enforcement (`MAX_ROWS_PER_QUERY`)
- Sensitive field stripping from query results

### Layer 5 — Output Guardrail
- PII masking in responses (`[EMAIL_REDACTED]`, etc.)
- Sensitive keyword filtering
- Hallucination detection (confidence language red flags)
- Response length cap (4000 characters)
- Numeric grounding check

### Layer 6 — Monitoring Guardrail
- Logs every interaction to `monitoring_logs` table
- Records: input, decisions, tools called/blocked, PII flags, processing time
- Computes overall risk score (0.0–1.0)

## Available Tools

The agent has access to 7 read-only tools:

| Tool | Description |
|------|-------------|
| `search_students` | Filter students by department, status, GPA, name |
| `get_student_details` | Fetch a specific student with their transactions |
| `search_courses` | Filter courses by department, level, price, active status |
| `get_course_details` | Fetch course details |
| `search_transactions` | Filter transactions by status, payment method, year |
| `get_transaction_details` | Fetch a specific transaction |
| `get_statistics` | Aggregate stats with optional grouping |

No write operations are exposed to the agent.