"""
Smoke tests for CholeraWatch modules.

These tests verify imports work and basic functions execute
without errors. They do NOT test with real API calls or data.
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
try:
    import pytest
except ImportError:
    pytest = None


# ── Import tests ─────────────────────────────────────────────

def test_config_imports():
    from src.config import (
        PROJECT_ROOT, DATA_RAW, DATA_PROCESSED, DATABASE_URL,
        OLLAMA_HOST, OLLAMA_MODEL, BANGLADESH_BBOX, NUM_DISTRICTS,
    )
    assert NUM_DISTRICTS == 64
    assert PROJECT_ROOT.exists()


def test_pipeline_imports():
    from src.pipeline.ingest_health import fetch_gho_cholera, search_hdx_datasets
    from src.pipeline.ingest_climate import compute_relative_humidity
    from src.pipeline.ingest_flood import download_glofas_discharge
    from src.pipeline.ingest_text import fetch_reliefweb_reports
    from src.pipeline.ingest_worldbank import fetch_wb_projects
    from src.pipeline.clean import standardize_district_names, add_time_columns


def test_features_imports():
    from src.features.build_features import (
        add_rainfall_lags,
        add_flood_features,
        add_seasonal_features,
        build_feature_matrix,
    )


def test_models_imports():
    from src.models.baseline import SeasonalNaive, fit_sarima
    from src.models.train import rolling_origin_splits, train_xgboost, train_random_forest
    from src.models.evaluate import regression_metrics, outbreak_metrics, compare_models


def test_llm_imports():
    from src.llm.rag import load_documents, chunk_text
    from src.llm.explainer import classify_risk_level, format_forecast_context
    from src.llm.guardrails import should_refuse, check_citations


# ── Unit tests ───────────────────────────────────────────────

def test_relative_humidity():
    """Test Magnus formula RH computation."""
    from src.pipeline.ingest_climate import compute_relative_humidity

    # At dewpoint == temperature, RH should be ~100%
    rh = compute_relative_humidity(np.array([25.0]), np.array([25.0]))
    assert abs(rh[0] - 100.0) < 0.1

    # Dewpoint below temperature → RH < 100%
    rh = compute_relative_humidity(np.array([30.0]), np.array([20.0]))
    assert 0 < rh[0] < 100


def test_standardize_district_names():
    from src.pipeline.clean import standardize_district_names

    df = pd.DataFrame({"district": ["Chittagong", " Comilla ", "Dhaka"]})
    result = standardize_district_names(df)
    assert result["district"].tolist() == ["chattogram", "cumilla", "dhaka"]


def test_add_time_columns():
    from src.pipeline.clean import add_time_columns

    df = pd.DataFrame({"date": ["2024-07-15", "2024-01-10"]})
    result = add_time_columns(df)
    assert "year" in result.columns
    assert "is_monsoon" in result.columns
    assert result.loc[0, "is_monsoon"] == 1   # July = monsoon
    assert result.loc[1, "is_monsoon"] == 0   # January ≠ monsoon


def test_seasonal_naive():
    from src.models.baseline import SeasonalNaive

    series = pd.Series(range(104))  # 2 years of weekly data
    model = SeasonalNaive(season_length=52)
    preds = model.predict(series)
    # Prediction at index 52 should equal value at index 0
    assert preds.iloc[52] == 0


def test_rainfall_lags():
    from src.features.build_features import add_rainfall_lags

    df = pd.DataFrame({
        "district": ["dhaka"] * 10,
        "year": [2024] * 10,
        "week": list(range(1, 11)),
        "precipitation_mm": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
    })
    result = add_rainfall_lags(df, lags=[1, 2])
    assert "rainfall_lag_1" in result.columns
    assert "rainfall_lag_2" in result.columns
    assert result["rainfall_lag_1"].iloc[1] == 10  # lag 1 of row 1 = row 0's value


def test_classify_risk_level():
    from src.llm.explainer import classify_risk_level

    assert classify_risk_level(5) == "low"
    assert classify_risk_level(30) == "moderate"
    assert classify_risk_level(100) == "high"
    assert classify_risk_level(200) == "very_high"


def test_should_refuse():
    from src.llm.guardrails import should_refuse

    refused, reason = should_refuse("What medication should I take for cholera?")
    assert refused is True

    refused, reason = should_refuse("What districts are at high risk this week?")
    assert refused is False


def test_check_citations():
    from src.llm.guardrails import check_citations

    answer = "Cases increased by 20% [Source: who_report.pdf]."
    sources = [{"source": "who_report.pdf", "score": 0.9}]
    result = check_citations(answer, sources)
    assert result["pass"] is True
    assert result["citation_count"] == 1

    answer = "Cases increased by 20% [Source: fake_source.pdf]."
    result = check_citations(answer, sources)
    assert result["pass"] is False


def test_chunk_text():
    from src.llm.rag import chunk_text

    text = " ".join([f"word{i}" for i in range(100)])
    chunks = chunk_text(text, chunk_size=30, overlap=5)
    assert len(chunks) >= 3
    assert all(len(c.split()) <= 30 for c in chunks)


def test_rolling_origin_splits():
    from src.models.train import rolling_origin_splits

    dates = pd.date_range("2020-01-01", periods=200, freq="W")
    df = pd.DataFrame({
        "date": dates,
        "district": ["dhaka"] * 200,
        "awd_cases": np.random.randint(0, 100, 200),
    })
    splits = rolling_origin_splits(df, min_train_weeks=104, test_weeks=4, step_weeks=4)
    assert len(splits) > 0
    # Verify no future leakage
    for train, test in splits:
        assert train["date"].max() < test["date"].min()


if __name__ == "__main__":
    test_functions = [
        test_config_imports,
        test_pipeline_imports,
        test_features_imports,
        test_relative_humidity,
        test_standardize_district_names,
        test_add_time_columns,
        test_seasonal_naive,
        test_rainfall_lags,
        test_classify_risk_level,
        test_should_refuse,
        test_check_citations,
        test_chunk_text,
        test_rolling_origin_splits,
    ]

    print("Running CholeraWatch test suite...")
    passed = 0
    for test_fn in test_functions:
        try:
            test_fn()
            print(f"  ✓ {test_fn.__name__}")
            passed += 1
        except Exception as e:
            print(f"  ✗ {test_fn.__name__}: {e}")

    print(f"\n{passed} / {len(test_functions)} tests passed.")
