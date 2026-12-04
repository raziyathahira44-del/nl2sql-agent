"""Settings. Defaults suit running the app on your Mac against the Docker MySQL (port 3307).
docker-compose overrides them for the containerised setup."""
import os

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3307"))
DB_NAME = os.getenv("DB_NAME", "shop")
DB_USER = os.getenv("DB_USER", "reader")            # SELECT-only user, never root
DB_PASSWORD = os.getenv("DB_PASSWORD", "reader_pass")

LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5-coder:7b")   # best result in eval.py, see README
# The Ollama client also reads OLLAMA_HOST (set to http://host.docker.internal:11434 inside Docker)

MAX_ROWS = int(os.getenv("MAX_ROWS", "200"))               # LIMIT added when the query has none
QUERY_TIMEOUT_MS = int(os.getenv("QUERY_TIMEOUT_MS", "5000"))
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "2"))         # 1 try + 1 self-correction
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "120"))       # seconds per model call
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "400"))   # caps runaway generations; a SQL answer needs ~150

# "Today" for relative dates ("last quarter", "this year") = latest date in the data,
# because a sample dataset does not move with the real calendar.
REFERENCE_DATE_SQL = os.getenv("REFERENCE_DATE_SQL", "SELECT MAX(order_date) FROM orders")
