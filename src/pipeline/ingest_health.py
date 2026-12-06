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
import time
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
    last_err = None
    for attempt in range(5):
        try:
            resp = requests.get(resource_url, timeout=120, stream=True)
            resp.raise_for_status()
            break
        except (requests.RequestException, ConnectionError) as e:
            last_err = e
            time.sleep(2 ** attempt)
    else:
        raise last_err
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


# ── Public district annual waterborne-disease series ─────────

PUBLIC_DISTRICT_DATA_URL = (
    "https://raw.githubusercontent.com/arman2018/"
    "waterborne-disease-in-Bangladesh-from-2017-2020/main/Model.data.AHC.xlsx"
)
PUBLIC_DISTRICT_DIR = DATA_RAW / "public_bbs_waterborne_2017_2020"
PUBLIC_DISTRICT_FILE = PUBLIC_DISTRICT_DIR / "Model.data.AHC.xlsx"
PUBLIC_DISTRICT_SOURCE = (
    "https://github.com/arman2018/waterborne-disease-in-Bangladesh-from-2017-2020"
)
PUBLIC_DISTRICT_PAPER = "https://doi.org/10.1371/journal.pntd.0012800"


def download_public_district_waterborne(out_dir: Path | None = None) -> Path:
    """Download published 64-district annual waterborne disease observations."""
    out_dir = out_dir or PUBLIC_DISTRICT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "Model.data.AHC.xlsx"
    if target.exists() and target.stat().st_size > 10_000:
        return target
    return download_hdx_resource(PUBLIC_DISTRICT_DATA_URL, target.name, out_dir)


def load_public_district_waterborne(filepath: Path | None = None) -> pd.DataFrame:
    """Load published 2017–2020 district-year counts (y1 = cholera)."""
    filepath = filepath or PUBLIC_DISTRICT_FILE
    if not filepath.exists():
        return pd.DataFrame(columns=["district", "year", "cholera_cases", "health_source", "outcome_temporal_resolution"])

    raw = pd.read_excel(filepath, sheet_name="Data", engine="openpyxl")
    required = {"Year", "Distirct", "y1"}
    if not required.issubset(raw.columns):
        raise ValueError(f"Unexpected public disease workbook columns: {list(raw.columns)}")

    from src.pipeline.clean import standardize_district_names

    out = raw[["Year", "Distirct", "y1"]].rename(
        columns={"Year": "year", "Distirct": "district", "y1": "cholera_cases"}
    )
    out = standardize_district_names(out)
    out["year"] = pd.to_numeric(out["year"], errors="raise").astype(int)
    out["cholera_cases"] = pd.to_numeric(out["cholera_cases"], errors="raise").astype(int)
    out["health_source"] = "Published district-year waterborne disease dataset (BBS-derived; 2017–2020)"
    out["outcome_temporal_resolution"] = "annual"
    return out


# ── Convenience ──────────────────────────────────────────────

def save_hdx_who_cholera_dashboard(out_dir: Path | None = None) -> Path:
    """Download WHO ArcGIS cholera workbook from HDX (open global/ country surveillance)."""
    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "who_cholera_dashboard.csv"
    legacy = out_dir / "who_cholera_dashboard.xlsx"
    if target.exists():
        return target
    if legacy.exists():
        return legacy
    resp = requests.get(
        "https://data.humdata.org/api/3/action/package_show",
        params={"id": "world-health-organization-who-cholera-data"},
        timeout=60,
    )
    resp.raise_for_status()
    url = None
    for res in resp.json()["result"].get("resources", []):
        if res.get("format") == "XLSX":
            url = res["url"]
            break
    if not url:
        raise RuntimeError("WHO cholera XLSX not found on HDX")
    return download_hdx_resource(url, "who_cholera_dashboard.csv", out_dir)


def load_bgd_cholera_from_dashboard(xlsx_path: Path | None = None) -> pd.DataFrame:
    """Extract Bangladesh cholera rows from WHO dashboard export (CSV or XLSX)."""
    xlsx_path = xlsx_path or DATA_RAW / "who_cholera_dashboard.xlsx"
    if not xlsx_path.exists():
        return pd.DataFrame()
    head = xlsx_path.read_bytes()[:4]
    if head != b"PK\x03\x04":
        whole = pd.read_csv(xlsx_path)
        if "iso_3_code" in whole.columns:
            sub = whole[whole["iso_3_code"] == "BGD"].copy()
            if "case_total" in sub.columns:
                sub["cases"] = pd.to_numeric(sub["case_total"], errors="coerce")
                sub["year"] = pd.to_datetime(sub["last_epiwk"], errors="coerce").dt.year
                return sub.groupby("year", as_index=False)["cases"].sum()
        return pd.DataFrame(columns=["year", "cases"])
    df = pd.read_excel(xlsx_path, sheet_name=None, engine="openpyxl")
    frames = []
    for _name, sheet in df.items():
        cols = {c.lower(): c for c in sheet.columns.astype(str)}
        country_col = next((cols[k] for k in cols if "country" in k), None)
        year_col = next((cols[k] for k in cols if k == "year" or "year" in k), None)
        cases_col = next((cols[k] for k in cols if "case" in k or "suspected" in k), None)
        if not country_col or not cases_col:
            continue
        sub = sheet[sheet[country_col].astype(str).str.contains("Bangladesh", case=False, na=False)].copy()
        if sub.empty:
            continue
        if year_col:
            sub = sub.rename(columns={year_col: "year", cases_col: "cases"})
            sub["year"] = pd.to_numeric(sub["year"], errors="coerce")
        else:
            sub = sub.rename(columns={cases_col: "cases"})
        sub["cases"] = pd.to_numeric(sub["cases"], errors="coerce")
        frames.append(sub[[c for c in ["year", "cases"] if c in sub.columns]])
    if not frames:
        return pd.DataFrame(columns=["year", "cases"])
    out = pd.concat(frames, ignore_index=True)
    out = out.dropna(subset=["cases"])
    if "year" in out.columns:
        out = out.groupby("year", as_index=False)["cases"].sum()
    return out.sort_values("year")


def ingest_all_health(out_dir: Path | None = None) -> dict[str, Path]:
    """Run all open-access health data ingestion steps."""
    paths = {}
    paths["gho_cholera"] = save_gho_cholera(out_dir)
    paths["who_cholera_dashboard"] = save_hdx_who_cholera_dashboard(out_dir)
    bgd = load_bgd_cholera_from_dashboard(paths["who_cholera_dashboard"])
    if not bgd.empty:
        p = (out_dir or DATA_RAW) / "who_cholera_bangladesh.csv"
        bgd.to_csv(p, index=False)
        paths["who_cholera_bgd"] = p
        logger.info("WHO Bangladesh cholera series: %d years", len(bgd))
    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest_all_health()
