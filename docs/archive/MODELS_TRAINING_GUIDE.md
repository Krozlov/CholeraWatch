# CholeraWatch — Model Training & AI Guide

This document summarizes **which models you need to train**, the order of execution, dependencies, and resource requirements.

---

## 1. Summary of Models

| Model | Need to Train? | Framework / Library | Compute / Hardware | Input Data | Target |
|---|---|---|---|---|---|
| **Seasonal Naïve** | ❌ No training (deterministic rule) | `pandas` / `numpy` | Minimal CPU (< 1 sec) | Historical weekly cases | Same-week prior year cases |
| **SARIMA** | ✅ Yes (fit statistical params per district/region) | `statsmodels` | Lightweight CPU (~10-30s) | Univariate weekly cases (+ optional climate exog) | Future weekly cases ($t+1, t+2, t+4$) |
| **Prophet** (Optional) | ✅ Yes (fit decomposable curves) | `prophet` | Lightweight CPU (~30-60s) | Dates + cases + holiday/regressors | Future weekly cases |
| **Random Forest** | ✅ Yes (train tree ensemble) | `scikit-learn` | Moderate CPU (1-3 mins, 2-4 cores) | Feature matrix (`X` ~ 30-50 features) | $y$ (AWD/cholera cases at $t+k$) |
| **XGBoost** | ✅ Yes (gradient boosted trees) | `xgboost` | Fast CPU (15-60s) | Feature matrix (`X` ~ 30-50 features) | $y$ (AWD/cholera cases at $t+k$) |
| **BART-Large-MNLI** | ❌ Pre-trained (zero-shot NLI) | `transformers` | CPU or GPU (~1.5 GB RAM) | News & situation report text | Entailment classification scores |
| **all-MiniLM-L6-v2** | ❌ Pre-trained (dense embedder) | `sentence-transformers` | CPU (~80 MB) | Text chunks from WHO/World Bank PDFs | 384-dim dense vectors |
| **Qwen 2.5 (14B / 7B)** | ❌ Pre-trained (inference via Ollama) | Ollama local server | 8-12 GB RAM (14B) or ~5 GB (7B) | RAG context + user prompts | Natural language explanations & answers |

---

## 2. Models You Actually Train

You will only train **tabular time-series and ML regression models**:
1. **SARIMA Baseline (`src/models/baseline.py`)**
   - Fits an autoregressive integrated moving average with seasonal period $s=52$ weeks.
   - Purpose: Benchmark model for Hypothesis H2.
2. **Random Forest Regressor (`src/models/train.py`)**
   - Ensemble of decision trees with bagging.
   - Purpose: Baseline non-linear tree model to evaluate against linear & boosting models.
3. **XGBoost Regressor (`src/models/train.py`)**
   - Primary forecasting engine.
   - Hyperparameters: learning rate = 0.05, max_depth = 6, subsample = 0.8, n_estimators = 500.
   - Evaluated across rolling-origin folds for lead times $k \in \{1, 2, 4\}$ weeks.

---

## 3. Data Pipeline & Training Sequence

Before running model training, the data pipeline stages must be executed:

```
Step 1: Ingestion
  src/pipeline/ingest_health.py      -> data/raw/
  src/pipeline/ingest_climate.py     -> data/raw/
  src/pipeline/ingest_flood.py       -> data/raw/
  src/pipeline/ingest_worldbank.py   -> data/raw/
  src/pipeline/ingest_text.py        -> data/raw/

Step 2: Cleaning & Merging
  src/pipeline/clean.py              -> data/processed/merged_panel.parquet

Step 3: Feature Engineering
  src/features/build_features.py     -> Feature matrix (lags 1-8, flood anomaly, temp anomaly, etc.)

Step 4: Training & Evaluation
  src/models/train.py                -> trains XGBoost & Random Forest across rolling-origin splits
  src/models/evaluate.py             -> computes MAE, RMSE, F1, PR-AUC, TreeSHAP, and ablation comparisons
```

---

## 4. Hardware and Memory Recommendations

- **ML Training (XGBoost, Random Forest, SARIMA):**
  - Requires: Standard laptop / PC CPU (4+ cores, 4-8 GB RAM).
  - Dedicated GPU is **not required**. Tabular dataset is under 50,000 rows.
- **LLM Reasoning (Qwen 2.5):**
  - 14B Q4 model via Ollama: ~9-11 GB RAM / VRAM.
  - If your system has 16 GB total RAM or less, use `qwen2.5:7b` (`ollama pull qwen2.5:7b`), which uses only ~4.5-5.5 GB RAM and performs accurately for RAG and explanation summarization.
