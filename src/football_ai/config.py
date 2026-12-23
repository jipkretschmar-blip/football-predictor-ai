"""Runtime configuration; secrets are read only from process environment."""
import os
from pathlib import Path
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = Path(os.getenv("FOOTBALL_AI_DB", str(PROJECT_ROOT / "data" / "football_ai.sqlite3")))
API_BASE_URL = os.getenv("THESTATSAPI_BASE_URL", "https://api.thestatsapi.com/api").rstrip("/")
LIVE_API_ENABLED = os.getenv("THESTATSAPI_ENABLED", "false").strip().lower() == "true"
REQUEST_TIMEOUT = float(os.getenv("THESTATSAPI_TIMEOUT", "15"))
