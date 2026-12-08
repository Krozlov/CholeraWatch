"""
Central configuration for the CholeraWatch project.

Loads environment variables from .env and defines all shared
paths, constants, and settings used across modules.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Project root ──────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ── Data paths ────────────────────────────────────────────────
DATA_DIR = PROJECT_ROOT / "data"
DATA_RAW = DATA_DIR / "raw"
DATA_PROCESSED = DATA_DIR / "processed"
DATA_BOUNDARIES = DATA_DIR / "boundaries"
SOURCES_DIR = PROJECT_ROOT / "sources"
PAPER_FIGURES = PROJECT_ROOT / "paper" / "figures"

# ── Model artifacts ──────────────────────────────────────────
MODELS_DIR = PROJECT_ROOT / "models"
MODELS_DIR.mkdir(exist_ok=True)

# ── Database ─────────────────────────────────────────────────
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'cholerawatch.db'}")

# ── LLM (Ollama + Qwen) ─────────────────────────────────────
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:14b")

# ── External API keys ───────────────────────────────────────
CDS_API_URL = os.getenv("CDS_API_URL", "https://cds.climate.copernicus.eu/api")
CDS_API_KEY = os.getenv("CDS_API_KEY", "")
EARTHDATA_USERNAME = os.getenv("EARTHDATA_USERNAME", "")
EARTHDATA_PASSWORD = os.getenv("EARTHDATA_PASSWORD", "")
GEE_SERVICE_ACCOUNT = os.getenv("GEE_SERVICE_ACCOUNT", "")
GEE_KEY_FILE = os.getenv("GEE_KEY_FILE", "")

# ── Bangladesh constants ─────────────────────────────────────
BANGLADESH_BBOX = {
    "north": 26.6,
    "south": 20.6,
    "west": 88.0,
    "east": 92.7,
}

# CDS API format: [North, West, South, East]
BANGLADESH_AREA_CDS = [
    BANGLADESH_BBOX["north"],
    BANGLADESH_BBOX["west"],
    BANGLADESH_BBOX["south"],
    BANGLADESH_BBOX["east"],
]

# ── Two-site study (icddr,b hospitals) ───────────────────────
# Approximate hospital locations (decimal degrees). Verify before publishing;
# climate is sampled at these points.
STUDY_SITES = {
    "dhaka": {"lat": 23.7779, "lon": 90.4006, "label": "icddr,b Dhaka Hospital (urban)"},
    "matlab": {"lat": 23.3590, "lon": 90.6840, "label": "icddr,b Matlab Hospital (rural)"},
}
STUDY_START_YEAR = 2000
STUDY_END_YEAR = 2021

NUM_DISTRICTS = 64
NUM_DIVISIONS = 8

# ── Feature engineering ──────────────────────────────────────
RAINFALL_LAG_WEEKS = list(range(1, 9))  # 1–8 week lags (per literature)
MONSOON_MONTHS = [6, 7, 8, 9]           # June–September

# ── ChromaDB ─────────────────────────────────────────────────
CHROMA_PERSIST_DIR = PROJECT_ROOT / "chroma_db"
CHROMA_COLLECTION_NAME = "cholerawatch_sources"

# ── FastAPI ──────────────────────────────────────────────────
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))
