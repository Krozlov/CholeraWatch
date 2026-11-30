"""
Zero-shot text classifier for cholera/flood news signals.

Uses NLI-based entailment to classify text without training data.
Model: facebook/bart-large-mnli (~1.5GB, CPU-friendly).

Features:
    - Classify ReliefWeb / WHO DON reports into risk categories
    - Generate weekly outbreak-signal counts per district
    - Feed into the feature matrix as text-derived features
"""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


# ── Candidate labels ─────────────────────────────────────────

CHOLERA_LABELS = [
    "cholera outbreak",
    "acute watery diarrhea",
    "flood damage",
    "water contamination",
    "sanitation failure",
    "health emergency",
    "normal conditions",
]

SEVERITY_LABELS = [
    "critical emergency",
    "serious concern",
    "moderate risk",
    "low risk",
    "no risk",
]


# ── Classifier ───────────────────────────────────────────────

def get_classifier(model_name: str = "facebook/bart-large-mnli"):
    """
    Load a zero-shot classification pipeline.

    Uses ~1.5GB RAM. Runs on CPU (slower) or GPU (faster).
    """
    from transformers import pipeline

    classifier = pipeline(
        "zero-shot-classification",
        model=model_name,
        device=-1,  # CPU; set to 0 for GPU
    )
    logger.info("Loaded zero-shot classifier: %s", model_name)
    return classifier


def classify_text(
    text: str,
    candidate_labels: list[str] | None = None,
    classifier=None,
    multi_label: bool = True,
) -> dict:
    """
    Classify a text snippet against candidate labels.

    Args:
        text: Input text (news report, DON bulletin, etc.).
        candidate_labels: Labels to test against.
        classifier: Pre-loaded pipeline (loads if None).
        multi_label: Allow multiple labels to be true.

    Returns:
        Dict with 'labels', 'scores', 'top_label', 'top_score'.
    """
    if classifier is None:
        classifier = get_classifier()

    candidate_labels = candidate_labels or CHOLERA_LABELS

    # Truncate long texts (model max ~1024 tokens)
    if len(text.split()) > 400:
        text = " ".join(text.split()[:400])

    result = classifier(text, candidate_labels, multi_label=multi_label)

    return {
        "labels": result["labels"],
        "scores": result["scores"],
        "top_label": result["labels"][0],
        "top_score": result["scores"][0],
    }


def classify_batch(
    texts: list[str],
    candidate_labels: list[str] | None = None,
    model_name: str = "facebook/bart-large-mnli",
) -> list[dict]:
    """Classify a batch of texts."""
    classifier = get_classifier(model_name)
    results = []

    for i, text in enumerate(texts):
        result = classify_text(text, candidate_labels, classifier)
        results.append(result)
        if (i + 1) % 10 == 0:
            logger.info("Classified %d / %d texts", i + 1, len(texts))

    return results


# ── Feature extraction ───────────────────────────────────────

def build_text_signal_features(
    reports_df: pd.DataFrame,
    text_col: str = "body",
    date_col: str = "date",
    district_col: str | None = None,
) -> pd.DataFrame:
    """
    Convert classified reports into weekly text-signal features.

    For each week, counts reports tagged as each label.
    Returns a DataFrame with columns: year, week, {label}_count.
    """
    classifier = get_classifier()

    # Classify all reports
    classifications = []
    for _, row in reports_df.iterrows():
        text = row.get(text_col, "")
        if not text or len(str(text).strip()) < 20:
            continue

        result = classify_text(str(text), classifier=classifier)
        entry = {
            date_col: row[date_col],
            "top_label": result["top_label"],
            "top_score": result["top_score"],
        }
        if district_col and district_col in row:
            entry[district_col] = row[district_col]

        # Add score for each label
        for label, score in zip(result["labels"], result["scores"]):
            entry[f"score_{label.replace(' ', '_')}"] = score

        classifications.append(entry)

    if not classifications:
        return pd.DataFrame()

    df = pd.DataFrame(classifications)
    df[date_col] = pd.to_datetime(df[date_col])
    df["year"] = df[date_col].dt.year
    df["week"] = df[date_col].dt.isocalendar().week.astype(int)

    # Count top labels per week
    weekly = (
        df.groupby(["year", "week", "top_label"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )

    # Rename columns
    weekly.columns = [
        f"{c}_count" if c not in ("year", "week") else c
        for c in weekly.columns
    ]

    logger.info("Text signal features: %d weeks × %d columns", *weekly.shape)
    return weekly


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Zero-shot classifier ready. Call classify_text('...') or build_text_signal_features(df).")
