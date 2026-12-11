"""
FastAPI backend for CholeraWatch.

Endpoints:
    GET  /health          — health check
    GET  /api/history     — historical case data
    POST /api/forecast    — run forecast for a district
    POST /api/explain     — explain a forecast in plain language
    POST /api/chat        — RAG chatbot question
    GET  /api/districts   — list of districts with latest risk
    GET  /api/worldbank   — World Bank projects overlay data
    GET  /api/monthly/history   — real monthly series + SARIMA backtest
    GET  /api/monthly/forecast  — SARIMA forecast with interval and risk level
    GET  /api/monthly/findings  — model comparison + lag analysis results
"""

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(
    title="CholeraWatch API",
    description="Flood-driven cholera risk forecasting for Bangladesh",
    version="0.1.0",
)

# Allow React dev server (localhost:5173) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response models ────────────────────────────────

class ForecastRequest(BaseModel):
    district: str
    lead_weeks: int = 4


class ForecastResponse(BaseModel):
    district: str
    lead_weeks: int
    predicted_cases: float
    risk_level: str
    uncertainty_lower: float | None = None
    uncertainty_upper: float | None = None
    top_drivers: list[dict] = []
    # Provenance: what actually produced this number.
    model_name: str | None = None
    model_horizon_weeks: int | None = None
    horizon_matched: bool = False
    data_source: str = "unknown"
    drivers_available: bool = False


class ExplainRequest(BaseModel):
    district: str
    lead_weeks: int = 4


class ExplainResponse(BaseModel):
    district: str
    explanation: str
    risk_level: str


class ChatRequest(BaseModel):
    question: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict] = []
    refused: bool = False


# ── Health check ─────────────────────────────────────────────

@app.get("/health")
def health_check():
    from src.config import OLLAMA_HOST, OLLAMA_MODEL

    ollama_status = "unreachable"
    try:
        import requests

        r = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=3)
        if r.ok:
            names = [m.get("name", "") for m in r.json().get("models", [])]
            ollama_status = "ok" if any(OLLAMA_MODEL.split(":")[0] in n for n in names) else "no_model"
    except Exception:
        pass

    return {
        "status": "ok",
        "service": "cholerawatch",
        "ollama": ollama_status,
        "ollama_host": OLLAMA_HOST,
        "ollama_model": OLLAMA_MODEL,
    }


# ── Data & model helpers ─────────────────────────────────────

def get_processed_data():
    from src.pipeline.clean import load_processed
    return load_processed()


def data_source_label(df) -> str:
    """Describe the panel's provenance so the UI can label it honestly."""
    if df.empty:
        return "none"
    col = df.get("is_synthetic_benchmark")
    if col is not None and len(col) and float(col.iloc[-1]) == 1.0:
        return "synthetic_benchmark"
    return "observed"


def _load_forecast_model(lead_weeks: int):
    """
    Load a model trained for the requested horizon.

    Returns (model, model_name, trained_horizon). A model trained for a
    different horizon is never passed off as the requested one: if no exact
    match exists, the 4-week model is returned with trained_horizon=4 and the
    caller must report the mismatch.
    """
    from src.models.train import load_model

    for name, horizon in (
        (f"xgboost_{lead_weeks}w", lead_weeks),
        (f"rf_{lead_weeks}w", lead_weeks),
        ("xgboost_4w", 4),
        ("rf_4w", 4),
    ):
        try:
            return load_model(name), name, horizon
        except FileNotFoundError:
            continue
    # Last resort: the smoke-test artifact. Not horizon-specific.
    try:
        return load_model("rf_benchmark_test"), "rf_benchmark_test", 4
    except FileNotFoundError:
        return None, None, None


def _quantile_band(model, X_latest) -> tuple[float, float] | None:
    """Model-derived spread: per-tree predictions for forests, else None."""
    import numpy as np

    estimators = getattr(model, "estimators_", None)
    if not estimators:
        return None
    try:
        tree_preds = np.array([float(t.predict(X_latest)[0]) for t in estimators])
    except Exception:
        return None
    if tree_preds.size < 2:
        return None
    return float(np.percentile(tree_preds, 10)), float(np.percentile(tree_preds, 90))


def _predict_district(df, district: str, lead_weeks: int) -> dict | None:
    """Run trained model inference and TreeSHAP for a district's latest row."""
    import numpy as np

    from src.features.build_features import build_feature_matrix
    from src.llm.explainer import classify_risk_level
    from src.models.train import prepare_xy

    dist_df = df[df["district"].str.lower() == district.strip().lower()].copy()
    if dist_df.empty:
        return None

    model, model_name, trained_horizon = _load_forecast_model(lead_weeks)
    if model is None:
        return None

    df_feat = build_feature_matrix(dist_df)
    X, _ = prepare_xy(df_feat)

    if hasattr(model, "feature_names_in_"):
        X = X.reindex(columns=list(model.feature_names_in_), fill_value=0)

    X_latest = X.iloc[[-1]]
    predicted = max(0.0, float(model.predict(X_latest)[0]))
    risk = classify_risk_level(predicted)

    band = _quantile_band(model, X_latest)
    if band is None:
        lo = hi = predicted
    else:
        lo, hi = max(0.0, band[0]), max(0.0, band[1])

    top_drivers = []
    drivers_available = False
    try:
        from src.models.evaluate import compute_shap_values

        shap_res = compute_shap_values(model, X_latest)
        shap_row = np.asarray(shap_res["shap_values"])[0]
        feat_names = shap_res["feature_names"]
        top_idx = np.argsort(np.abs(shap_row))[-5:][::-1]
        for idx in top_idx:
            sv = float(shap_row[idx])
            fv = float(X_latest.iloc[0, idx])
            top_drivers.append({
                "feature": feat_names[idx],
                "importance": round(abs(sv), 3),
                "impact": "Positive" if sv >= 0 else "Negative (Protective)",
                "shap_value": round(sv, 3),
                "feature_value": round(fv, 3),
            })
        drivers_available = bool(top_drivers)
    except Exception as e:
        logger.warning("SHAP computation failed for %s (%s): %s", district, model_name, e)

    return {
        "predicted": round(predicted, 1),
        "risk": risk,
        "uncertainty_lower": round(lo, 1),
        "uncertainty_upper": round(hi, 1),
        "top_drivers": top_drivers,
        "model_name": model_name,
        "model_horizon_weeks": trained_horizon,
        "horizon_matched": trained_horizon == lead_weeks,
        "drivers_available": drivers_available,
    }


# ── Districts ────────────────────────────────────────────────

@app.get("/api/districts")
def list_districts():
    """List all 64 Bangladesh districts with latest risk metrics."""
    df = get_processed_data()
    if df.empty:
        return {"districts": [], "message": "No processed data loaded."}

    latest_date = df["date"].max()
    latest_df = df[df["date"] == latest_date].copy()

    division_map = {
        "dhaka": "Dhaka", "gazipur": "Dhaka", "narayanganj": "Dhaka", "tangail": "Dhaka",
        "sylhet": "Sylhet", "sunamganj": "Sylhet", "moulvibazar": "Sylhet", "habiganj": "Sylhet",
        "kurigram": "Rangpur", "rangpur": "Rangpur", "gaibandha": "Rangpur", "dinajpur": "Rangpur",
        "chattogram": "Chattogram", "cumilla": "Chattogram", "feni": "Chattogram", "noakhali": "Chattogram",
        "khulna": "Khulna", "jashore": "Khulna", "satkhira": "Khulna", "bagerhat": "Khulna",
        "barishal": "Barishal", "patuakhali": "Barishal", "bhola": "Barishal",
        "rajshahi": "Rajshahi", "bogura": "Rajshahi", "pabna": "Rajshahi",
        "mymensingh": "Mymensingh", "netrokona": "Mymensingh", "jamalpur": "Mymensingh",
    }

    districts = []
    for _, row in latest_df.iterrows():
        d_name = str(row["district"]).capitalize()
        cases = int(row.get("awd_cases", 0))
        flood_val = float(row.get("flood_flag", 0))
        if flood_val == 0 and "discharge_mean_m3s" in row:
            flood_val = min(1.0, float(row["discharge_mean_m3s"]) / 2500.0)

        # Risk classification
        if cases > 180 or flood_val > 0.8:
            risk = "very_high"
        elif cases > 100 or flood_val > 0.5:
            risk = "high"
        elif cases > 40:
            risk = "moderate"
        else:
            risk = "low"

        div = division_map.get(str(row["district"]).lower(), "Bangladesh")

        districts.append({
            "name": d_name,
            "division": div,
            "risk": risk,
            "predictedCases": cases,
            "floodIndex": round(flood_val, 2),
        })

    # Sort high risk first
    risk_order = {"very_high": 0, "high": 1, "moderate": 2, "low": 3}
    districts.sort(key=lambda x: (risk_order.get(x["risk"], 4), -x["predictedCases"]))

    return {"districts": districts, "latest_date": str(latest_date), "count": len(districts)}


# ── History ──────────────────────────────────────────────────

@app.get("/api/history")
def get_history(district: str | None = None, year: int | None = None):
    """Get historical weekly case and climate data."""
    df = get_processed_data()
    if df.empty:
        return {"data": [], "message": "No processed data loaded."}

    if district:
        df = df[df["district"].str.lower() == district.strip().lower()]
    if year:
        df = df[df["year"] == year]

    records = df[["district", "date", "year", "week", "awd_cases", "precipitation_mm", "temp_c"]].to_dict(orient="records")
    return {"data": records[:500], "total_rows": len(records)}


# ── Forecast ─────────────────────────────────────────────────

@app.post("/api/forecast", response_model=ForecastResponse)
def forecast(req: ForecastRequest):
    """
    Forecast for a district at a given lead time.

    Uses the trained model. If no model exists, or the district is unknown, the
    response says so explicitly (HTTP 404 / 503) instead of inventing a number.
    """
    df = get_processed_data()
    if df.empty:
        raise HTTPException(
            status_code=503,
            detail="No processed panel loaded. Run the ingestion and cleaning pipeline first.",
        )

    source = data_source_label(df)
    pred = _predict_district(df, req.district, req.lead_weeks)
    if pred is not None:
        return ForecastResponse(
            district=req.district,
            lead_weeks=req.lead_weeks,
            predicted_cases=pred["predicted"],
            risk_level=pred["risk"],
            uncertainty_lower=pred["uncertainty_lower"],
            uncertainty_upper=pred["uncertainty_upper"],
            top_drivers=pred["top_drivers"],
            model_name=pred["model_name"],
            model_horizon_weeks=pred["model_horizon_weeks"],
            horizon_matched=pred["horizon_matched"],
            data_source=source,
            drivers_available=pred["drivers_available"],
        )

    if df["district"].str.lower().str.contains(req.district.strip().lower()).any():
        raise HTTPException(
            status_code=503,
            detail=f"No trained forecast model is available for district '{req.district}'.",
        )
    raise HTTPException(
        status_code=404,
        detail=f"Unknown district '{req.district}'. Call GET /api/districts for valid names.",
    )


# ── Explain ──────────────────────────────────────────────────

@app.post("/api/explain", response_model=ExplainResponse)
def explain(req: ExplainRequest):
    """Generate a plain-language explanation for a district forecast via Qwen."""
    try:
        fc = forecast(ForecastRequest(district=req.district, lead_weeks=req.lead_weeks))
    except HTTPException:
        raise

    shap_features = [
        {
            "feature": d["feature"],
            "shap_value": d.get("shap_value", d.get("importance", 0.0)),
            "feature_value": d.get("feature_value", 0.0),
        }
        for d in fc.top_drivers
    ]

    try:
        from src.llm.explainer import explain_forecast

        explanation = explain_forecast(
            district=fc.district,
            forecast_value=fc.predicted_cases,
            risk_level=fc.risk_level,
            lead_weeks=fc.lead_weeks,
            shap_top_features=shap_features,
            uncertainty_lower=fc.uncertainty_lower,
            uncertainty_upper=fc.uncertainty_upper,
        )
    except Exception as e:
        logger.warning("LLM explanation failed (%s), using template fallback.", e)
        caveats = []
        if fc.data_source == "synthetic_benchmark":
            caveats.append("This forecast comes from synthetic benchmark data and is not a real-world prediction.")
        if not fc.horizon_matched:
            caveats.append(
                f"The active model was trained for a {fc.model_horizon_weeks}-week horizon, not {fc.lead_weeks} weeks."
            )
        if not fc.drivers_available:
            caveats.append("Driver attribution was unavailable, so no specific causes are claimed.")
        explanation = (
            f"For {fc.district} at a {fc.lead_weeks}-week horizon, the model projects "
            f"{fc.predicted_cases} cases ({fc.risk_level.replace('_', ' ').upper()} risk). "
            + (" ".join(caveats) if caveats else "")
        ).strip()

    return ExplainResponse(
        district=req.district,
        explanation=explanation,
        risk_level=fc.risk_level,
    )


# ── Chat (RAG) ───────────────────────────────────────────────

@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    """
    RAG chatbot endpoint.

    Uses guardrails → retrieval → Qwen generation.
    """
    try:
        from src.llm.guardrails import safe_ask
        result = safe_ask(req.question)
        return ChatResponse(
            answer=result["answer"],
            sources=[
                {"source": s["source"], "score": s.get("score", 0)}
                for s in result.get("sources", [])
            ],
            refused=result.get("refused", False),
        )
    except Exception as e:
        logger.error("Chat error: %s", e)
        raise HTTPException(status_code=500, detail=f"Chat error: {str(e)}")


# ── KPIs (live dashboard metrics) ────────────────────────────

@app.get("/api/kpis")
def dashboard_kpis():
    """National KPIs for Overview — derived from processed panel and CV artifacts."""
    import json

    import pandas as pd

    from src.config import DATA_RAW, MODELS_DIR

    df = get_processed_data()
    payload = {
        "national_risk": "unknown",
        "high_risk_districts": 0,
        "mean_rainfall_30d_mm": None,
        "model_pr_auc": None,
        "model_horizon_weeks": 4,
        "data_is_synthetic": True,
        "latest_date": None,
    }

    if df.empty:
        return payload

    if "is_synthetic_benchmark" in df.columns:
        payload["data_is_synthetic"] = bool(df["is_synthetic_benchmark"].max() == 1)

    latest_date = df["date"].max()
    payload["latest_date"] = str(latest_date)
    latest_df = df[df["date"] == latest_date]

    cases = latest_df.get("awd_cases", pd.Series(dtype=float))
    flood = latest_df.get("flood_flag", pd.Series(dtype=float))
    high = 0
    for i in range(len(latest_df)):
        c = float(cases.iloc[i]) if len(cases) else 0
        f = float(flood.iloc[i]) if len(flood) else 0
        if c > 100 or f > 0.5:
            high += 1
    payload["high_risk_districts"] = high

    if high >= 12:
        payload["national_risk"] = "elevated"
    elif high >= 6:
        payload["national_risk"] = "moderate"
    else:
        payload["national_risk"] = "stable"

    df_sorted = df.sort_values("date")
    cutoff = pd.to_datetime(latest_date) - pd.Timedelta(days=30)
    recent = df_sorted[pd.to_datetime(df_sorted["date"]) >= cutoff]
    if "precipitation_mm" in recent.columns:
        payload["mean_rainfall_30d_mm"] = round(float(recent["precipitation_mm"].mean()), 1)

    cv_path = MODELS_DIR / "cv_summary_4w.json"
    if cv_path.exists():
        with open(cv_path, encoding="utf-8") as f:
            cv = json.load(f)
        folds = cv.get("fold_metrics", [])
        if folds:
            payload["model_mae_xgb"] = round(
                sum(f["xgboost"]["mae"] for f in folds) / len(folds), 2
            )

    metrics_path = MODELS_DIR / "outbreak_metrics_4w.json"
    if metrics_path.exists():
        with open(metrics_path, encoding="utf-8") as f:
            om = json.load(f)
        payload["model_pr_auc"] = om.get("xgboost", {}).get("pr_auc")

    return payload


@app.get("/api/district-annual")
def district_annual(year: int | None = None):
    """Real annual district counts (BBS 2017-2020) with per-capita rate and climate."""
    from src.models import district_service as ds
    try:
        return ds.districts(year)
    except ds.DistrictDataMissing as e:
        raise HTTPException(status_code=503, detail=f"District data not available: {e}")


@app.get("/api/boundaries")
def district_boundaries():
    """District GeoJSON for map overlay (point centroids until official SHP is added)."""
    import json

    from src.config import DATA_BOUNDARIES

    path = DATA_BOUNDARIES / "bgd_adm2_districts.geojson"
    if not path.exists():
        path_hint = "bgd_adm2_districts.geojson"
        return {
            "type": "FeatureCollection",
            "features": [],
            "message": f"Run python -m src.pipeline.ingest_boundaries → data/boundaries/{path_hint}",
        }
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/text-signals")
def text_signals():
    """Weekly zero-shot text tag counts (ingested or sample)."""

    import pandas as pd

    from src.config import DATA_RAW

    path = DATA_RAW / "text_signal_counts.csv"
    if not path.exists():
        return {"data": [], "message": "Run python -m src.pipeline.ingest_open_access"}
    df = pd.read_csv(path)
    return {"data": df.to_dict(orient="records"), "count": len(df)}


# ── Real monthly series (icddr,b) ────────────────────────────

def _monthly(fn, *args):
    from src.models import monthly_service as ms
    try:
        return getattr(ms, fn)(*args)
    except ms.MonthlyDataMissing as e:
        raise HTTPException(status_code=503, detail=f"Real monthly data not available: {e}")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/api/monthly/history")
def monthly_history():
    """Observed monthly confirmed cholera (2000–2021), climate, and SARIMA backtest."""
    return _monthly("history")


@app.get("/api/monthly/forecast")
def monthly_forecast(months: int = 3):
    """SARIMA forecast beyond the last observed month, with 90% interval and risk level."""
    return _monthly("forecast", months)


@app.get("/api/monthly/findings")
def monthly_findings():
    """Model comparison and climate lag analysis from the latest saved results."""
    return _monthly("findings")


# ── World Bank overlay ───────────────────────────────────────

@app.get("/api/live/outlook")
def live_outlook(months: int = 3):
    """Weather-style seasonal outlook from today plus live climate conditions."""
    from src.models import live_service
    from src.models.monthly_service import MonthlyDataMissing
    try:
        return live_service.outlook(months)
    except MonthlyDataMissing as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/api/worldbank")
def worldbank_projects():
    """Get World Bank projects for map overlay (supports RQ4)."""
    import json
    from src.config import DATA_RAW

    projects_file = DATA_RAW / "worldbank_projects_bgd.json"
    if not projects_file.exists():
        return {
            "projects": [],
            "message": "Run `python -m src.pipeline.ingest_worldbank` first.",
        }

    with open(projects_file, "r", encoding="utf-8") as f:
        projects = json.load(f)

    return {"projects": projects, "count": len(projects)}


# ── Built dashboard (server deployment) ─────────────────────
# Registered last so it never shadows an API route. No-op without a build.

def _mount_dashboard() -> None:
    import os
    from app.api.static_dashboard import mount_dashboard
    dist = Path(os.getenv("DASHBOARD_DIST", Path(__file__).resolve().parents[1] / "dashboard" / "dist"))
    if mount_dashboard(app, dist):
        logger.info("Serving dashboard from %s", dist)


_mount_dashboard()


# ── Entry point ──────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    from src.config import API_HOST, API_PORT

    uvicorn.run(
        "app.api.main:app",
        host=API_HOST,
        port=API_PORT,
        reload=True,
    )
