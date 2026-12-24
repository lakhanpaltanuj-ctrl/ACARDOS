from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
LOW_RESOURCE_PREVIEW = os.getenv("ACADOS_LOW_RESOURCE") == "1"
DATA_DIR = Path(os.environ.get("ACADOS_DATA_ROOT", BASE_DIR)) / ("preview-small" if LOW_RESOURCE_PREVIEW else "data")
POLICIES_DIR = DATA_DIR / "policies"
CHROMA_DIR = DATA_DIR / "chroma_db"
DB_PATH = DATA_DIR / "acados.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
POLICIES_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_DIR.mkdir(parents=True, exist_ok=True)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_LLM_MODEL = os.getenv("OLLAMA_LLM_MODEL", "qwen3:4b-instruct")
OLLAMA_FAST_MODEL = os.getenv("OLLAMA_FAST_MODEL", "llama3.2:3b")
if LOW_RESOURCE_PREVIEW:
    # No fallback to a larger generation model, including detailed plans.
    OLLAMA_FAST_MODEL = OLLAMA_LLM_MODEL = "qwen3:0.6b"
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_TIMEOUT_SECONDS = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "25"))
OLLAMA_FIRST_TOKEN_SECONDS = float(os.getenv("OLLAMA_FIRST_TOKEN_SECONDS", "12"))
OLLAMA_THREADS = max(1, int(os.getenv("OLLAMA_THREADS", "2")))
LLM_TEMPERATURE = 0.3

# Task-specific output token limits (replaces fixed 256/500 limit)
AGENT_MAX_TOKENS = {
    "orchestrator": 450,
    "attendance": 650,
    "performance": 700,
    "intervention": 1300,
    "knowledge": 750,
    # Task complexity tiers used by synthesizer & streaming endpoint
    "simple": 450,          # 300–500 tokens
    "analytical": 800,      # 600–900 tokens
    "detailed_plan": 1300,  # 1000–1500 tokens
}

MAX_AGENT_STEPS = 6
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".txt"}

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
