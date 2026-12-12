# Project-wide settings: weekly forecasting pipeline, API, dashboard data and chatbot.
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DATA = ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
LIVE = DATA / "live"
BOUNDARIES = DATA / "boundaries"
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
MODELS_DIR = ROOT / "models"
SOURCES_DIR = ROOT / "sources"

# Raw source files of the weekly model
RAW_WEEKLY = RAW / "figshare_monir2026" / "weekly_cholera_climate.csv"
RAW_MONTHLY = RAW / "figshare_monir2026" / "cholera_cases_monthly.csv"
RAW_SEROTYPE = RAW / "figshare_monir2026" / "pathogen_serotype_data.csv"
RAW_NINO34 = RAW / "noaa_psl" / "noaa_psl_nino34_anom.data"
RAW_ONI = RAW / "noaa_psl" / "noaa_psl_oni.data"
RAW_DMI = RAW / "noaa_psl" / "noaa_psl_dmi_had_long.data"
RAW_GLOFAS = RAW / "glofas_openmeteo" / "glofas_river_discharge_weekly.csv"

# Raw files of the dashboard's District map and World Bank pages (not used by the model)
RAW_DISTRICT_CASES = RAW / "district" / "Model.data.AHC.xlsx"
RAW_DISTRICT_POPULATION = RAW / "district" / "bgd_admpop_adm2_2022.csv"
RAW_DISTRICT_CLIMATE = RAW / "district" / "nasa_power_weekly_district.csv"
RAW_WORLDBANK = RAW / "worldbank" / "worldbank_projects_bgd.json"

# Forecast horizons in weeks (direct strategy: one model per horizon)
HORIZONS = [1, 2, 4, 8]

# Rolling-origin benchmark: each test year is forecast by models trained only on earlier targets
BENCHMARK_TEST_YEARS = list(range(2011, 2025))

# Final strict hold-out: tuned and fitted on targets up to 2018, then frozen and scored on 2019 onward
HOLDOUT_START = "2019-01-01"
TUNING_VALID_YEARS = list(range(2013, 2019))   # inner CV years inside the training period

# COVID-19 disruption to hospital attendance (April 2020 - December 2021)
COVID_START, COVID_END = "2020-04-01", "2021-12-31"

# "Above-normal week": weekly count above the 90th percentile of the previous five years
OUTBREAK_QUANTILE = 0.90
OUTBREAK_LOOKBACK_YEARS = 5

CALIBRATION_WEEKS = 104   # last two years of each training set, used to estimate predictive dispersion
SEED = 42

# Locations used by the live updater (Dhaka Hospital and the three GloFAS river cells of the weekly data)
DHAKA = {"lat": 23.7779, "lon": 90.4006}
RIVER_CELLS = {"Brahmaputra": (25.175, 89.675), "Ganges": (24.125, 88.875), "Meghna": (23.925, 90.825)}

# Chatbot (Ollama + Qwen) and vector store
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:14b")
CHROMA_PERSIST_DIR = ROOT / "chroma_db"
CHROMA_COLLECTION_NAME = "cholerawatch_sources"

# API server
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))

for _p in (INTERIM, PROCESSED, RESULTS, FIGURES, MODELS_DIR):
    _p.mkdir(parents=True, exist_ok=True)
