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
| District cholera counts, 64 districts, 2017–2020 (yearly) | Published BBS-derived waterborne-disease dataset | District map page only (descriptive; too short to forecast) |
| World Bank projects in Bangladesh | [World Bank Projects API](https://projects.worldbank.org/) | World Bank page |
| Live weather, ENSO/IOD, river flow | NASA POWER, NOAA PSL, Copernicus GloFAS v5 | Outlook page and chatbot; refreshed daily on the server; never used as research data |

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
pytest -q                                   # 116 tests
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

The live site runs on the NGW server (BINUS). The API and dashboard listen only on the server's `127.0.0.1:8000`, and Qwen 2.5 14B runs there through Ollama; you reach both through an SSH tunnel.

```powershell
.\scripts\deploy_ngw.ps1                                          # build dashboard, copy code + data, set up (~10–20 min first time)
ssh ngw "cd ~/CholeraWatch && bash scripts/ngw_server.sh restart"  # (re)start the API + dashboard; run after every deploy
.\scripts\ngw-tunnel.ps1                                          # keep this window open, then browse http://localhost:8000
```

| Command (`bash scripts/ngw_server.sh …`) | What it does |
|---|---|
| `setup` | Python environment, dependencies, chatbot index, tests (run by the deploy script) |
| `start` / `stop` / `restart` / `status` / `logs` | Run and check the server (`stop` also stops an older copy left on the port) |
| `update` | Refresh live climate (NASA POWER, NOAA) and, with `CDS_API_KEY` in `.env`, river flow (GloFAS) |
| `schedule` | Run `update` every day at 06:15 (one crontab line) |
| `river-study` | Does river flow explain or forecast cholera? (`scripts/analyze_river.py`, ~2 min) |
| `eval` / `evallog` | Full chatbot evaluation with blind AI grading (1–2 h in the background) |

Only committed code is deployed; `.env` is never copied. GitHub Actions runs the Python tests and the dashboard build on every push.

## Live outlook

The dashboard's home page reads like a weather forecast. It has two parts:

- **Seasonal outlook for the next three months from today:** the typical number of confirmed cases for each calendar month at icddr,b Dhaka in 2011–2021 (median and 10th–90th percentile), shown as low, moderate, elevated or peak season. Case data end in December 2021, so this is a seasonal normal, not a count of this year's cases.
- **Live conditions at Dhaka:** rainfall and temperature against their 2000–2021 normals (NASA POWER), El Niño and the Indian Ocean Dipole (NOAA PSL), and river flow on the Brahmaputra and Ganges (Copernicus GloFAS). They are shown for awareness only, because climate did not improve the forecasts.
- **Chatbot:** questions about now ("what's the situation this month?") get the same outlook and readings as a cited passage, so the answer gives this month's usual level, the latest conditions, and says that current case counts are not published. Greetings and thanks get a short reply without sources.

The dashboard has a light and a dark theme (it follows the device setting and remembers the choice), a water-drop mascot whose mood follows the season, and rotating prevention tips from the WHO cholera fact sheet.

```bash
python -m src.pipeline.update_live          # refresh NASA POWER + NOAA into data/live/ (no key needed)
python -m src.pipeline.ingest_glofas        # river flow, 2000 to now; needs CDS_API_KEY in .env (--check tests the key)
python scripts/analyze_river.py             # river flow vs cholera: SARIMAX on the same folds + negative binomial lags
```

On the server, `bash scripts/ngw_server.sh update` does both, and `bash scripts/ngw_server.sh schedule` runs them every day at 06:15. For river flow, create a free account at [ewds.climate.copernicus.eu](https://ewds.climate.copernicus.eu), accept the GloFAS licence on the dataset's Download tab, copy the API key from your profile page, and add `CDS_API_KEY=...` to `.env` on the server (never commit it). `data/live/` is git-ignored; the live update never changes the research data in `data/raw/`.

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
app/api (FastAPI /api/monthly/*, /api/live/outlook; serves the built dashboard) ──► app/dashboard (React)
src/pipeline/update_live.py, ingest_glofas.py ──► data/live/ (NASA POWER, NOAA, GloFAS)
src/llm (hybrid BM25 + embeddings, optional reranker, forecast and live-outlook
         grounding, guardrails, Qwen via Ollama) ──► /api/chat
```

## Repository structure

```
src/pipeline/   data loaders and validation          src/models/   training, evaluation, SARIMA, benchmark, serving
src/features/   feature engineering                  src/llm/      RAG, keyword search, reranker, forecast + live grounding, guardrails
scripts/        experiments, figures, evaluations,   app/          FastAPI backend and React dashboard
                deployment
data/eval/      chatbot evaluation questions         sources/      chatbot corpus
results/        time-stamped outputs                 paper/        report, figures, screenshots
tests/          automated tests (pytest)                  docs/archive/ superseded guides and prototypes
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

This tool is for **decision support only** and does not replace public health authorities. Forecasts use case data that end in December 2021; the live outlook is the usual seasonal pattern, not a count of current cases. All outputs should be validated by domain experts before use in policy decisions.
