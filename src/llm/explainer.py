"""
Forecast explainer — converts ML outputs into plain-language summaries.

Takes a forecast result (district, risk level, SHAP drivers, uncertainty)
and produces a natural-language explanation via Qwen.
"""

import logging

import numpy as np
import pandas as pd

from src.config import OLLAMA_HOST, OLLAMA_MODEL

logger = logging.getLogger(__name__)


EXPLAINER_SYSTEM_PROMPT = """You are CholeraWatch, an AI that explains cholera risk forecasts to public health planners in Bangladesh.

RULES:
1. Use plain, non-technical language.
2. Always state the district name, forecast period, and risk level.
3. List the top 3 drivers from the SHAP analysis with their direction (increase/decrease risk).
4. Mention the uncertainty range if provided.
5. End with a brief actionable recommendation.
6. Never invent numbers — use only what is provided in the data.
7. This is decision support only — not medical or official guidance."""


def format_forecast_context(
    district: str,
    forecast_value: float,
    risk_level: str,
    lead_weeks: int,
    shap_top_features: list[dict],
    uncertainty_lower: float | None = None,
    uncertainty_upper: float | None = None,
) -> str:
    """
    Format forecast data into a structured context string for the LLM.

    Args:
        district: District name.
        forecast_value: Predicted case count or risk score.
        risk_level: 'low', 'moderate', 'high', or 'very_high'.
        lead_weeks: Forecast horizon in weeks.
        shap_top_features: List of dicts with 'feature', 'shap_value', 'feature_value'.
        uncertainty_lower/upper: Optional confidence bounds.
    """
    lines = [
        f"District: {district}",
        f"Forecast horizon: {lead_weeks} weeks ahead",
        f"Predicted cases: {forecast_value:.1f}",
        f"Risk level: {risk_level}",
    ]

    if uncertainty_lower is not None and uncertainty_upper is not None:
        lines.append(f"90% prediction interval: [{uncertainty_lower:.1f}, {uncertainty_upper:.1f}]")

    lines.append("\nTop drivers (SHAP analysis):")
    for i, feat in enumerate(shap_top_features[:5], 1):
        direction = "increases" if feat["shap_value"] > 0 else "decreases"
        lines.append(
            f"  {i}. {feat['feature']} = {feat['feature_value']:.2f} "
            f"→ {direction} risk (SHAP = {feat['shap_value']:+.2f})"
        )

    return "\n".join(lines)


def explain_forecast(
    district: str,
    forecast_value: float,
    risk_level: str,
    lead_weeks: int,
    shap_top_features: list[dict],
    uncertainty_lower: float | None = None,
    uncertainty_upper: float | None = None,
    model: str | None = None,
) -> str:
    """
    Generate a plain-language explanation for a district forecast.

    Returns the LLM-generated explanation text.
    """
    from src.llm.rag import query_ollama

    context = format_forecast_context(
        district=district,
        forecast_value=forecast_value,
        risk_level=risk_level,
        lead_weeks=lead_weeks,
        shap_top_features=shap_top_features,
        uncertainty_lower=uncertainty_lower,
        uncertainty_upper=uncertainty_upper,
    )

    prompt = f"""Based on the following forecast data, write a brief plain-language summary 
for a public health planner. Include the risk level, top drivers, and a recommended action.

{context}

Write 3-4 sentences. Be specific about the district and time frame."""

    explanation = query_ollama(
        prompt=prompt,
        model=model,
        system_prompt=EXPLAINER_SYSTEM_PROMPT,
        temperature=0.3,
    )

    logger.info("Generated explanation for %s (%dw ahead, risk=%s)", district, lead_weeks, risk_level)
    return explanation


def classify_risk_level(
    forecast_value: float,
    thresholds: dict | None = None,
) -> str:
    """
    Classify a forecast value into a risk level.

    Default thresholds are based on typical AWD case distributions
    and should be calibrated on actual data.
    """
    thresholds = thresholds or {
        "low": 10,
        "moderate": 50,
        "high": 150,
    }
    if forecast_value <= thresholds["low"]:
        return "low"
    elif forecast_value <= thresholds["moderate"]:
        return "moderate"
    elif forecast_value <= thresholds["high"]:
        return "high"
    else:
        return "very_high"


def batch_explain(
    forecasts_df: pd.DataFrame,
    shap_values: np.ndarray,
    feature_names: list[str],
    lead_weeks: int = 4,
    top_n_features: int = 3,
) -> pd.DataFrame:
    """
    Generate explanations for all districts in a forecast DataFrame.

    Args:
        forecasts_df: DataFrame with columns: district, predicted_cases.
        shap_values: SHAP values array (n_samples × n_features).
        feature_names: Feature names matching SHAP columns.
        lead_weeks: Forecast horizon.
        top_n_features: Number of top drivers to include.

    Returns:
        DataFrame with added columns: risk_level, explanation.
    """
    results = forecasts_df.copy()
    explanations = []

    for idx, row in results.iterrows():
        risk = classify_risk_level(row["predicted_cases"])

        # Get top SHAP features for this prediction
        shap_row = shap_values[idx]
        top_indices = np.argsort(np.abs(shap_row))[-top_n_features:][::-1]
        top_features = [
            {
                "feature": feature_names[i],
                "shap_value": float(shap_row[i]),
                "feature_value": 0.0,  # Would need X_test values
            }
            for i in top_indices
        ]

        try:
            explanation = explain_forecast(
                district=row["district"],
                forecast_value=row["predicted_cases"],
                risk_level=risk,
                lead_weeks=lead_weeks,
                shap_top_features=top_features,
            )
        except Exception as e:
            logger.warning("Failed to explain %s: %s", row["district"], e)
            explanation = f"Forecast: {row['predicted_cases']:.0f} cases ({risk} risk)."

        explanations.append({"risk_level": risk, "explanation": explanation})

    result_df = pd.DataFrame(explanations)
    results["risk_level"] = result_df["risk_level"]
    results["explanation"] = result_df["explanation"]
    return results
