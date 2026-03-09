"""
Central configuration — loaded from environment variables.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # Supabase
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")

    # OpenAI
    EURI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    EURI_BASE_URL: str = ""   # empty = use OpenAI default endpoint
    EURI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")

    # FastAPI
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))

    # Guardrails — tuneable thresholds
    MAX_INPUT_LENGTH: int = int(os.getenv("MAX_INPUT_LENGTH", "2000"))
    RISK_SCORE_THRESHOLD: float = float(os.getenv("RISK_SCORE_THRESHOLD", "0.7"))
    MAX_TOOLS_PER_TURN: int = int(os.getenv("MAX_TOOLS_PER_TURN", "5"))
    MAX_ROWS_PER_QUERY: int = int(os.getenv("MAX_ROWS_PER_QUERY", "100"))

    # Allowed & blocked tool actions
    ALLOWED_OPERATIONS: list[str] = ["SELECT", "search", "get", "list", "count", "filter"]
    BLOCKED_OPERATIONS: list[str] = ["DROP", "DELETE", "TRUNCATE", "UPDATE", "INSERT", "ALTER", "CREATE"]

    # Sensitive fields never returned in responses
    SENSITIVE_FIELDS: list[str] = ["password", "password_hash", "secret", "token", "api_key"]


settings = Settings()
