# CholeraWatch

**Forecasting cholera in Bangladesh from hospital surveillance and climate data, with a retrieval-grounded decision-support chatbot.**

CholeraWatch compares statistical and machine-learning forecasts of monthly confirmed cholera at icddr,b (2000–2021), tests whether climate improves them, serves the best model through an API and dashboard, and answers questions with a Qwen 2.5 chatbot that cites its sources.

## Key results (real data)

| Question | Result |
|---|---|
| Best forecaster | **SARIMA**: MAE 14.1 cases/month one month ahead vs 20.1 for seasonal naive (paired Wilcoxon p = 0.001) |
| Does machine learning beat it? | No — XGBoost and Random Forest do not beat the seasonal baseline significantly |
| Does climate improve forecasts? | No — rainfall adds nothing; ENSO/IOD make forecasts worse |
| Climate lag associations | None significant after Benjamini–Hochberg correction (28 tests) |
| Out-of-sample backtest 2016–2021 | SARIMA MAE 10.4 vs 16.6 for seasonal naive |
| Chatbot (48 questions) | Correct behaviour 83% with retrieval vs 56% without |

Details: `PROJECT_CHECKLIST.md` (status) and `results/` (all outputs).

## Data

| Dataset | Source | Notes |
|---|---|---|
| Monthly confirmed *V. cholerae* O1, 2000–2021 (264 months, 8,222 cases) | Das et al. (2023), *Sci Rep* 13:6411, Supplementary Table 3 | One pooled series (essentially Dhaka); reconciled to the published totals |
| Rainfall, temperature, humidity | NASA POWER, monthly, at Dhaka | No API key needed |
| ENSO (Niño 3.4) and IOD (DMI) | NOAA Physical Sciences Laboratory | 1998–2021 |
| 64-district panel | Synthetic benchmark | Dashboard demo pages only, never results |

`data/raw/` is git-ignored; see `PROJECT_CHECKLIST.md` for how each file was obtained and checked.

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv-local
.\.venv-local\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -q                                   # 72 tests
```

**Experiments** (laptop CPU, a few minutes):

```powershell
python scripts/run_two_site.py --cases data/raw/icddrb_monthly_cholera.csv --climate data/raw/climate_power_monthly.csv --indices data/raw/climate_indices_monthly.csv
python scripts/analyze_lags.py  --cases data/raw/icddrb_monthly_cholera.csv --climate data/raw/climate_power_monthly.csv --indices data/raw/climate_indices_monthly.csv
python scripts/make_figures.py
```

**Chatbot** (Qwen 2.5 runs on the NGW GPU server; keep the tunnel open in a second window):

```powershell
ssh -N -L 11434:127.0.0.1:11434 ngw
python scripts/build_findings_source.py     # refresh the findings document from results/
python chatbot.py --build-index             # build the vector store, then exit
python chatbot.py                           # chat
python scripts/eval_retrieval.py            # retrieval check (no Qwen)
python scripts/evaluate_rag.py run          # H4 evaluation (RAG vs no-RAG)
```

**Web app**:

```powershell
uvicorn app.api.main:app --reload --port 8000
cd app/dashboard; npm install; npm run dev  # http://localhost:5173
```

## How it works

```
icddr,b counts + NASA POWER + NOAA indices
        │  src/pipeline/two_site.py        validate, merge, lag indices, COVID flag
        ▼
src/features/build_features.py             past-only features (no leakage)
        ▼
src/models/ + scripts/run_two_site.py      rolling-origin CV with gap = lead; SARIMA, XGBoost, RF, baselines
        ▼
results/ ──► paper/figures/ , sources/cholerawatch_findings.md
        ▼
app/api (FastAPI /api/monthly/*) ──► app/dashboard (React)
src/llm (hybrid BM25 + embedding retrieval, Qwen via Ollama, guardrails) ──► /api/chat
```

## Repository structure

```
src/pipeline/   data loaders and validation          src/models/   training, evaluation, SARIMA, serving
src/features/   feature engineering                  src/llm/      RAG, keyword search, guardrails
scripts/        experiments, figures, evaluations    app/          FastAPI backend and React dashboard
data/eval/      chatbot evaluation questions         sources/      chatbot corpus
results/        time-stamped outputs                 paper/        figures and screenshots
tests/          72 automated tests
```

## Research questions

- **RQ1.** At what lags are rainfall, temperature, humidity, ENSO and IOD associated with cholera?
- **H1.** Climate features improve forecast accuracy.
- **H2.** Machine-learning models outperform classical baselines.
- **H3.** Lag structure differs between urban Dhaka and rural Matlab (needs per-site data).
- **H4.** Retrieval makes chatbot answers more faithful and correct.

## License

MIT

## Disclaimer

This tool is for **decision support only** and does not replace public health authorities. Forecasts use data that end in December 2021. All outputs should be validated by domain experts before use in policy decisions.
