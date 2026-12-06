"""
Ingest World Bank data — projects, documents, and indicators.

Data sources:
    G1. World Bank Projects & Operations API
    G2. World Bank Documents & Reports API
    G3. World Bank Indicators API
"""

import json
import logging
from pathlib import Path

import pandas as pd
import requests

from src.config import DATA_RAW

logger = logging.getLogger(__name__)


# ── Projects & Operations API ────────────────────────────────

PROJECTS_API = "https://search.worldbank.org/api/v2/projects"


def fetch_wb_projects(
    country_code: str = "BD",
    query: str = "WASH flood cholera",
    rows: int = 50,
) -> list[dict]:
    """
    Fetch World Bank projects for Bangladesh related to WASH/flood.
    """
    resp = requests.get(
        PROJECTS_API,
        params={
            "format": "json",
            "countrycode_exact": country_code,
            "qterm": query,
            "rows": rows,
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    projects = []
    proj_data = data.get("projects", {})
    if not proj_data:
        resp = requests.get(
            PROJECTS_API,
            params={"format": "json", "countrycode_exact": country_code, "rows": rows},
            timeout=30,
        )
        resp.raise_for_status()
        proj_data = resp.json().get("projects", {})
    for proj_id, proj in proj_data.items():
        if isinstance(proj, dict):
            projects.append({
                "project_id": proj.get("id", proj_id),
                "name": proj.get("project_name", ""),
                "status": proj.get("status", ""),
                "approval_date": proj.get("boardapprovaldate", ""),
                "closing_date": proj.get("closingdate", ""),
                "total_cost_usd": proj.get("totalamt", 0),
                "sector": proj.get("sector1", {}).get("Name", ""),
                "url": proj.get("url", ""),
            })

    logger.info("Fetched %d World Bank projects for %s", len(projects), country_code)
    return projects


# ── Documents & Reports API ──────────────────────────────────

DOCUMENTS_API = "https://search.worldbank.org/api/v3/wds"


def fetch_wb_documents(
    query: str = "Bangladesh flood cholera WASH",
    rows: int = 20,
) -> list[dict]:
    """
    Fetch World Bank documents (PADs, diagnostics) related to
    Bangladesh flood/WASH/cholera for the RAG corpus.
    """
    resp = requests.get(
        DOCUMENTS_API,
        params={
            "format": "json",
            "qterm": query,
            "rows": rows,
            "fl": "docdt,display_title,url,abstract",
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    documents = []
    for doc_id, doc_info in data.get("documents", {}).items():
        if isinstance(doc_info, dict):
            documents.append({
                "doc_id": doc_id,
                "title": doc_info.get("display_title", ""),
                "date": doc_info.get("docdt", ""),
                "abstract": doc_info.get("abstract", ""),
                "url": doc_info.get("url", ""),
            })

    logger.info("Fetched %d World Bank documents", len(documents))
    return documents


# ── Indicators API ───────────────────────────────────────────

INDICATORS_API = "https://api.worldbank.org/v2"

# Key WASH & health indicator codes
INDICATOR_CODES = {
    "sanitation_safely_managed": "SH.STA.SMSS.ZS",
    "water_basic_access": "SH.H2O.BASW.ZS",
    "handwashing_basic": "SH.STA.HYGN.ZS",
    "diarrhea_treatment_ors": "SH.STA.ORCF.ZS",
}


def fetch_wb_indicator(
    indicator_code: str,
    country_code: str = "BD",
    per_page: int = 100,
) -> pd.DataFrame:
    """Fetch a single World Bank indicator time series for a country."""
    url = f"{INDICATORS_API}/country/{country_code}/indicator/{indicator_code}"
    resp = requests.get(
        url,
        params={"format": "json", "per_page": per_page},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    if len(data) < 2:
        return pd.DataFrame()

    records = []
    for entry in data[1]:
        if entry.get("value") is not None:
            records.append({
                "year": int(entry["date"]),
                "value": float(entry["value"]),
            })

    df = pd.DataFrame(records).sort_values("year")
    df["indicator"] = indicator_code
    return df


def fetch_all_wb_indicators(country_code: str = "BD") -> pd.DataFrame:
    """Fetch all configured World Bank indicators and combine."""
    frames = []
    for name, code in INDICATOR_CODES.items():
        df = fetch_wb_indicator(code, country_code)
        df["indicator_name"] = name
        frames.append(df)
        logger.info("Fetched indicator '%s' (%s): %d data points", name, code, len(df))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


# ── Save everything ──────────────────────────────────────────

def ingest_all_worldbank(out_dir: Path | None = None) -> dict[str, Path]:
    """Run all World Bank data ingestion steps."""
    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}

    # Projects
    projects = fetch_wb_projects()
    p = out_dir / "worldbank_projects_bgd.json"
    with open(p, "w", encoding="utf-8") as f:
        json.dump(projects, f, indent=2)
    paths["projects"] = p

    # Documents
    documents = fetch_wb_documents()
    p = out_dir / "worldbank_documents_bgd.json"
    with open(p, "w", encoding="utf-8") as f:
        json.dump(documents, f, indent=2)
    paths["documents"] = p

    # Indicators
    indicators = fetch_all_wb_indicators()
    p = out_dir / "worldbank_indicators_bgd.csv"
    indicators.to_csv(p, index=False)
    paths["indicators"] = p

    logger.info("World Bank ingestion complete: %s", list(paths.keys()))
    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest_all_worldbank()
