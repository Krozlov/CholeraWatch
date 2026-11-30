"""
Ingest health outcome data — cholera / acute watery diarrhea (AWD).

Data sources:
    A1. WHO Global Cholera & AWD Dashboard (HDX)   — open CSV download
    A2. WHO GHO OData API                          — open JSON
    A3. DGHS / IEDCR Surveillance                  — formal request required
    A5. HDX Bangladesh Health Indicators            — open CSV
"""

import json
import logging
from pathlib import Path

import pandas as pd
import requests

from src.config import DATA_RAW

logger = logging.getLogger(__name__)

# ── WHO GHO OData API ────────────────────────────────────────

GHO_BASE_URL = "https://ghoapi.azureedge.net/api"

# Indicator codes for cholera (verify against GHO /Indicator endpoint)
GHO_CHOLERA_CASES = "WHS3_49"       # Number of reported cases: Cholera
GHO_CHOLERA_DEATHS = "WHS3_50"      # Number of reported deaths: Cholera


def fetch_gho_cholera(country_iso3: str = "BGD") -> pd.DataFrame:
    """
    Fetch cholera case/death counts from the WHO GHO OData API.

    Returns a DataFrame with columns: year, cases, deaths.
    """
    records = []
    for code, label in [
        (GHO_CHOLERA_CASES, "cases"),
        (GHO_CHOLERA_DEATHS, "deaths"),
    ]:
        url = f"{GHO_BASE_URL}/{code}?$filter=SpatialDim eq '{country_iso3}'"
        logger.info("GET %s", url)
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        data = resp.json().get("value", [])
        for row in data:
            records.append({
                "year": int(row.get("TimeDim", 0)),
                label: row.get("NumericValue"),
            })

    if not records:
        logger.warning("No GHO cholera data returned for %s", country_iso3)
        return pd.DataFrame(columns=["year", "cases", "deaths"])

    df = pd.DataFrame(records)
    df = df.groupby("year").first().reset_index().sort_values("year")
    return df


def save_gho_cholera(out_dir: Path | None = None) -> Path:
    """Download WHO GHO cholera data for Bangladesh and save as CSV."""
    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    df = fetch_gho_cholera()
    path = out_dir / "who_gho_cholera_bgd.csv"
    df.to_csv(path, index=False)
    logger.info("Saved %d rows → %s", len(df), path)
    return path


# ── HDX Cholera Dashboard ────────────────────────────────────

HDX_CKAN_API = "https://data.humdata.org/api/3/action"


def search_hdx_datasets(query: str = "cholera bangladesh", rows: int = 10) -> list[dict]:
    """
    Search HDX for datasets matching a query.
    Returns a list of dataset metadata dicts.
    """
    url = f"{HDX_CKAN_API}/package_search"
    resp = requests.get(url, params={"q": query, "rows": rows}, timeout=30)
    resp.raise_for_status()
    results = resp.json().get("result", {}).get("results", [])
    return [
        {
            "name": r["name"],
            "title": r["title"],
            "url": f"https://data.humdata.org/dataset/{r['name']}",
            "resources": [
                {"name": res["name"], "format": res["format"], "url": res["url"]}
                for res in r.get("resources", [])
            ],
        }
        for r in results
    ]


def download_hdx_resource(resource_url: str, filename: str, out_dir: Path | None = None) -> Path:
    """Download a single HDX resource file."""
    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    logger.info("Downloading %s → %s", resource_url, path)
    resp = requests.get(resource_url, timeout=60, stream=True)
    resp.raise_for_status()
    with open(path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)
    logger.info("Saved %s", path)
    return path


# ── DGHS / IEDCR (placeholder — requires formal request) ────

def load_dghs_surveillance(filepath: str | Path) -> pd.DataFrame:
    """
    Load DGHS/IEDCR AWD surveillance data from a local file.

    This data must be obtained via a formal data-sharing request to:
        - Director, IEDCR (iedcr.gov.bd)
        - Line Director, CDC, DGHS

    Expected columns after cleaning:
        district, year, week, awd_cases, cholera_confirmed
    """
    path = Path(filepath)
    if path.suffix == ".csv":
        df = pd.read_csv(path)
    elif path.suffix in (".xls", ".xlsx"):
        df = pd.read_excel(path)
    else:
        raise ValueError(f"Unsupported file format: {path.suffix}")

    logger.info("Loaded DGHS surveillance: %d rows from %s", len(df), path)
    return df


# ── Convenience ──────────────────────────────────────────────

def ingest_all_health(out_dir: Path | None = None) -> dict[str, Path]:
    """Run all open-access health data ingestion steps."""
    paths = {}
    paths["gho_cholera"] = save_gho_cholera(out_dir)
    # TODO: Add HDX WHO cholera dashboard download once resource URL confirmed
    # TODO: Add HDX Bangladesh health indicators download
    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest_all_health()
