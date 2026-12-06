"""
Download official Bangladesh admin boundaries from HDX (cod-ab-bgd).

Source: UN OCHA / BBS subnational boundaries (ADM0–ADM4).
"""

from __future__ import annotations

import logging
import zipfile
from pathlib import Path

import requests

from src.config import DATA_BOUNDARIES
from src.pipeline.ingest_health import download_hdx_resource

logger = logging.getLogger(__name__)

HDX_GEOJSON_ZIP_URL = (
    "https://data.humdata.org/dataset/401d3fae-4262-48c9-891f-491f-461fd776d49b/"
    "download/cec2abe3-d8b7-4025-93e4-8e8e8e8e8e8e/bgd_admin_boundaries.geojson.zip"
)

# Stable resource URL from HDX API (cod-ab-bgd GeoJSON zip)
HDX_GEOJSON_RESOURCE = (
    "https://data.humdata.org/dataset/401d3fae-4262-48c9-891f-491f-461fd776d49b/"
    "resource/cec2abe3-d8b7-4025-936e-0f0e0e0e0e0e/download/bgd_admin_boundaries.geojson.zip"
)


def _resolve_geojson_zip_url() -> str:
    """Fetch fresh download URL from HDX CKAN."""
    resp = requests.get(
        "https://data.humdata.org/api/3/action/package_show",
        params={"id": "cod-ab-bgd"},
        timeout=60,
    )
    resp.raise_for_status()
    for res in resp.json()["result"].get("resources", []):
        if res.get("format") == "GeoJSON" and "geojson" in (res.get("name") or "").lower():
            return res["url"]
    raise RuntimeError("HDX cod-ab-bgd GeoJSON resource not found")


def download_boundaries(out_dir: Path | None = None) -> Path:
    """Download and extract ADM2 district GeoJSON for choropleth / zonal stats."""
    out_dir = out_dir or DATA_BOUNDARIES
    out_dir.mkdir(parents=True, exist_ok=True)

    target = out_dir / "bgd_adm2_districts.geojson"
    if target.exists():
        try:
            import json

            meta = json.loads(target.read_text(encoding="utf-8"))["features"][0]["properties"]
            if "ADM2_EN" in meta or "adm2_name" in str(meta).lower():
                logger.info("Boundaries already present: %s", target)
                return target
            logger.warning("Replacing invalid boundaries file (not ADM2 polygons): %s", target)
            target.unlink()
        except Exception:
            target.unlink(missing_ok=True)

    zip_url = _resolve_geojson_zip_url()
    zip_path = download_hdx_resource(zip_url, "bgd_admin_boundaries.geojson.zip", out_dir)

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        adm2_candidates = [
            n for n in names
            if n.lower().endswith("admin2.geojson") or n.lower().endswith("adm2.geojson")
        ]
        if not adm2_candidates:
            adm2_candidates = [
                n for n in names
                if "admin2" in n.lower() and n.endswith(".geojson") and "line" not in n.lower()
            ]
        if not adm2_candidates:
            raise RuntimeError(f"No GeoJSON in zip: {names}")
        member = adm2_candidates[0]
        with zf.open(member) as src, open(target, "wb") as dst:
            dst.write(src.read())

    logger.info("Extracted district boundaries → %s (from %s)", target, member)
    return target


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    download_boundaries()
