# CholeraWatch

**Forecasting cholera in Bangladesh from hospital surveillance and climate data, with a retrieval-grounded decision-support chatbot.**

CholeraWatch benchmarks statistical and machine-learning forecasts of monthly confirmed cholera at icddr,b (2000–2021) on leak-free rolling-origin tests, checks whether climate improves them, serves the best model through an API and dashboard, and answers questions with a Qwen 2.5 chatbot that cites its sources and quotes the model's own forecast.

## Key results (real data)

| Question | Result |
|---|---|
| Best forecaster (9 approaches) | **SARIMA**: MAE 14.1 cases/month one month ahead vs 20.1 for seasonal naive (paired Wilcoxon p = 0.001); best CRPS at every lead |
| Machine learning (XGBoost, Random Forest, LSTM)? | No significant gain; the LSTM is significantly *worse* than seasonal naive |
| ETS, Prophet? | Not better than SARIMA (Prophet's 3-month edge is not significant, p = 0.79) |
| Does climate improve forecasts? | No — rainfall adds nothing; ENSO/IOD make forecasts worse |
| Climate lag associations | None significant after Benjamini–Hochberg correction (28 tests) |
| Overfitting? | No — R² 0.50 on 2001–2015, 0.47 on unseen 2016–2021 (MAE 10.4 vs 16.6 for seasonal naive) |
| Prediction intervals | Too narrow for every model (SARIMA's 80% interval covers 72%) |
| Chatbot, 104 questions | Correct behaviour **90%** with retrieval vs 43% without; blind AI-graded correctness 1.78 vs 1.09 (p < 0.001) |

Full write-up: `paper/CholeraWatch Final Report.docx`. Status and to-do: `PROJECT_CHECKLIST.md`. All outputs: `results/` (time-stamped).

## Data

| Dataset | Source | Notes |
|---|---|---|
| Monthly confirmed *V. cholerae* O1, 2000–2021 (264 months, 8,222 cases) | Das et al. (2023), *Sci Rep* 13:6411, Supplementary Table 3 ([doi](https://doi.org/10.1038/s41598-023-33576-3)) | One pooled series (essentially Dhaka); reconciled to the published totals |
| Rainfall, temperature, humidity | [NASA POWER](https://power.larc.nasa.gov/), monthly, at Dhaka | No API key needed |
| ENSO (Niño 3.4) and IOD (DMI) | [NOAA PSL](https://psl.noaa.gov/data/timeseries/month/) | 1998–2021 |
| 64-district panel | Synthetic benchmark | Dashboard demo pages only, never results |

`data/raw/` is git-ignored; `PROJECT_CHECKLIST.md` says how each file was obtained and checked. WHO national counts were checked and not used (they end in 2000).

## District-level open data (annual, 2017–2020)

A second pipeline builds a district panel from public sources, for context and the map pages:

```bash
python -m src.pipeline.ingest_open_access --skip-climate   # boundaries, WHO/HDX health, BBS population, World Bank (~minutes)
python -m src.pipeline.ingest_nasa_power                   # district-week NASA POWER climate at HDX centroids (~30–45 min)
python -m src.pipeline.clean                               # merge to a district panel
```

| File | Source |
|------|--------|
| `data/boundaries/bgd_adm2_districts.geojson` | HDX `cod-ab-bgd` |
| `data/raw/who_gho_cholera_bgd.csv` | WHO GHO OData |
| `data/raw/who_cholera_dashboard.csv` | WHO / HDX cholera dashboard |
| `data/raw/bgd_admpop_adm2_2022.csv` | HDX BBS 2022 ADM2 population |
| `data/raw/nasa_power_weekly_district.csv` | NASA POWER API |
| `data/raw/public_bbs_waterborne_2017_2020/Model.data.AHC.xlsx` | Published annual district waterborne-disease counts (BBS-derived) |
| `data/raw/worldbank_*` | World Bank APIs |

The public workbook has cholera counts by district for 2017–2020, annual rather than weekly. The cleaning pipeline joins these annual outcomes only to matching years and does not spread them over weeks; WHO country totals stay national context, never district labels. Four annual observations per district are too few for weekly forecasting or rolling-origin evaluation, so the weekly training command rejects this panel; weekly DGHS/IEDCR AWD data still needs a formal request (`data/data_request_*.md`). The API serves it at `/api/kpis`, `/api/boundaries` and `/api/text-signals`.

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv-local
.\.venv-local\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -q                                   # 104 tests
```

**Experiments** (laptop CPU):

```powershell
$args3 = "--cases data/raw/icddrb_monthly_cholera.csv --climate data/raw/climate_power_monthly.csv --indices data/raw/climate_indices_monthly.csv"
python scripts/run_two_site.py $args3.Split()     # main model comparison (~5 min)
python scripts/benchmark_extended.py              # + ETS, Prophet, LSTM, interval scores (~3 min)
python scripts/train_test_metrics.py              # training vs test accuracy
python scripts/analyze_lags.py $args3.Split()     # lag analysis (~2 min)
python scripts/make_figures.py                    # report figures
```

**Chatbot** (Qwen 2.5 runs on the NGW GPU server; keep `scripts\ngw-tunnel.ps1` open in a second window):

```powershell
python scripts/build_findings_source.py     # refresh the findings document from results/
python chatbot.py --build-index             # build the vector store, then exit
python chatbot.py                           # chat
```

Options: `RAG_RETRIEVAL=hybrid|dense|bm25` (default hybrid), `RAG_RERANK=1` (cross-encoder reranker, off by default).

**Web app, locally**:

```powershell
uvicorn app.api.main:app --reload --port 8000
cd app/dashboard; npm install; npm run dev  # http://localhost:5173
```

## Deployment on the NGW server

```powershell
.\scripts\deploy_ngw.ps1                                       # build dashboard, copy code + data, set up (~10–20 min first time)
ssh ngw "cd ~/CholeraWatch && bash scripts/ngw_server.sh start" # API + dashboard on the server's 127.0.0.1:8000
powershell -ExecutionPolicy Bypass -File scripts\ngw-tunnel.ps1 # then open http://localhost:8000
```

`ngw_server.sh` also has `stop`, `status`, `logs`, and `eval` (the full chatbot evaluation with blind AI grading, 1–2 h in the background; follow with `evallog`). Only committed code is deployed.

## Chatbot evaluation

```powershell
python scripts/evaluate_rag.py run --questions data/eval/rag_eval_questions_v2.jsonl [--rerank]
python scripts/grade_with_llm.py --dir results/rag_eval_<time>          # blind grading by Qwen
python scripts/evaluate_rag.py score --dir results/rag_eval_<time> --sheet grading_sheet_llm_qwen2.5-14b.csv
python scripts/eval_retrieval.py                                         # retrieval hit rate (no Qwen)
```

## How it works

```
icddr,b counts + NASA POWER + NOAA indices
        │  src/pipeline/two_site.py              validate, merge, lag indices, COVID flag
        ▼
src/features/build_features.py                   past-only features (no leakage)
        ▼
src/models/ + scripts/run_two_site.py            rolling-origin CV, gap = lead: SARIMA(X), XGBoost, RF, baselines
src/models/extended.py + benchmark_extended.py   ETS, Prophet, LSTM, coverage / Winkler / CRPS
        ▼
results/ ──► paper/figures/ , sources/cholerawatch_findings.md
        ▼
app/api (FastAPI /api/monthly/*, serves the built dashboard) ──► app/dashboard (React)
src/llm (hybrid BM25 + embeddings, optional reranker, forecast grounding,
         guardrails, Qwen via Ollama) ──► /api/chat
```

## Repository structure

```
src/pipeline/   data loaders and validation          src/models/   training, evaluation, SARIMA, benchmark, serving
src/features/   feature engineering                  src/llm/      RAG, keyword search, reranker, forecast grounding, guardrails
scripts/        experiments, figures, evaluations,   app/          FastAPI backend and React dashboard
                deployment
data/eval/      chatbot evaluation questions         sources/      chatbot corpus
results/        time-stamped outputs                 paper/        report, figures, screenshots
tests/          104 automated tests                  docs/archive/ superseded guides and prototypes
```

## Research questions

- **RQ1.** At what lags are rainfall, temperature, humidity, ENSO and IOD associated with cholera? — *None significant.*
- **H1.** Climate features improve forecast accuracy. — *Not supported.*
- **H2.** Machine-learning models outperform classical baselines. — *Not supported.*
- **H3.** Lag structure differs between urban Dhaka and rural Matlab. — *Not testable with the published pooled series.*
- **H4.** Retrieval makes chatbot answers more faithful and correct. — *Supported.*

## License

MIT

## Disclaimer

This tool is for **decision support only** and does not replace public health authorities. Forecasts use data that end in December 2021. All outputs should be validated by domain experts before use in policy decisions.
