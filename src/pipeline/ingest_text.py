"""
Ingest text signals — ReliefWeb reports and WHO Disease Outbreak News.

Data sources:
    H1. ReliefWeb API v2     — flood/cholera reports for Bangladesh
    H2. WHO DON API          — Disease Outbreak News
"""

import json
import logging
from pathlib import Path

import pandas as pd
import requests

from src.config import DATA_RAW

logger = logging.getLogger(__name__)


# ── ReliefWeb API ────────────────────────────────────────────

RELIEFWEB_API = "https://api.reliefweb.int/v2/reports"
APP_NAME = "cholerawatch"


def fetch_reliefweb_reports(
    query: str = "flood cholera",
    country: str = "Bangladesh",
    limit: int = 100,
    max_pages: int = 10,
) -> list[dict]:
    """
    Fetch reports from ReliefWeb API matching a query for a given country.

    Paginates through results up to max_pages * limit total records.
    Returns list of dicts with: title, body, date, source, url.
    """
    all_reports = []
    offset = 0

    for page in range(max_pages):
        payload = {
            "filter": {
                "operator": "AND",
                "conditions": [
                    {"field": "country.name", "value": country},
                ],
            },
            "query": {"value": query},
            "fields": {
                "include": ["title", "body", "date", "source", "country", "url"],
            },
            "limit": limit,
            "offset": offset,
        }

        resp = requests.post(
            f"{RELIEFWEB_API}?appname={APP_NAME}",
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        total = data.get("totalCount", 0)
        items = data.get("data", [])

        for item in items:
            fields = item.get("fields", {})
            all_reports.append({
                "reliefweb_id": item.get("id"),
                "title": fields.get("title"),
                "body": fields.get("body", ""),
                "date": fields.get("date", {}).get("created"),
                "source": (
                    fields.get("source", [{}])[0].get("name")
                    if fields.get("source")
                    else None
                ),
                "url": fields.get("url"),
            })

        offset += limit
        if offset >= total:
            break

    logger.info("Fetched %d ReliefWeb reports for '%s' in %s", len(all_reports), query, country)
    return all_reports


def save_reliefweb_reports(out_dir: Path | None = None) -> Path:
    """Download ReliefWeb flood/cholera reports and save as JSON + CSV."""
    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)

    reports = fetch_reliefweb_reports()

    # Save full JSON (with body text for RAG)
    json_path = out_dir / "reliefweb_reports_bgd.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(reports, f, indent=2, ensure_ascii=False)

    # Save CSV summary (without body for quick analysis)
    df = pd.DataFrame(reports).drop(columns=["body"], errors="ignore")
    csv_path = out_dir / "reliefweb_reports_bgd.csv"
    df.to_csv(csv_path, index=False)

    logger.info("Saved %d reports → %s, %s", len(reports), json_path, csv_path)
    return json_path


# ── WHO Disease Outbreak News ────────────────────────────────

WHO_DON_API = "https://www.who.int/api/news/diseaseoutbreaknews"


def fetch_who_don(search_term: str = "cholera Bangladesh", limit: int = 50) -> list[dict]:
    """
    Fetch Disease Outbreak News from the WHO API.

    Returns list of dicts with: id, title, date, overview, url.
    """
    # WHO DON API may have rate limits; be polite
    resp = requests.get(
        WHO_DON_API,
        params={"$orderby": "PublicationDate desc", "$top": limit},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    items = data.get("value", data) if isinstance(data, dict) else data
    if not isinstance(items, list):
        logger.warning("Unexpected WHO DON response format.")
        return []

    results = []
    search_lower = search_term.lower()
    for item in items:
        title = item.get("Title", item.get("title", ""))
        if search_lower in title.lower() or "cholera" in title.lower():
            results.append({
                "don_id": item.get("DonId", item.get("Id")),
                "title": title,
                "date": item.get("PublicationDate", item.get("DatePublished")),
                "overview": item.get("Overview", item.get("Summary", "")),
                "url": item.get("UrlName", ""),
            })

    logger.info("Filtered %d WHO DON items matching '%s'", len(results), search_term)
    return results


def save_who_don(out_dir: Path | None = None) -> Path:
    """Download WHO DON cholera reports and save as JSON."""
    out_dir = out_dir or DATA_RAW
    out_dir.mkdir(parents=True, exist_ok=True)

    items = fetch_who_don()
    path = out_dir / "who_don_cholera_bgd.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)

    logger.info("Saved %d DON items → %s", len(items), path)
    return path


# ── Convenience ──────────────────────────────────────────────

def ingest_all_text(out_dir: Path | None = None) -> dict[str, Path]:
    """Run all text signal ingestion steps."""
    paths = {}
    try:
        paths["reliefweb"] = save_reliefweb_reports(out_dir)
    except Exception as e:
        logger.warning("ReliefWeb ingest skipped (%s)", e)
    try:
        paths["who_don"] = save_who_don(out_dir)
    except Exception as e:
        logger.warning("WHO DON ingest skipped (%s)", e)
    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ingest_all_text()
