# Predicting Flood-Driven Cholera Risk in South Asia

**Working title:** *CholeraWatch: Machine Learning Forecasting of Flood-Driven Cholera Risk in Bangladesh, with an LLM Decision-Support Layer*

**Origin:** Option 3 of the topic list: cholera and monsoon flooding in South Asia (Bangladesh/India), chosen because the World Bank is already a major investor in flood defense and water infrastructure there, which gives the work a clear "so what".

---

## 1. Goal and deliverables

| # | Deliverable | Description |
|---|---|---|
| D1 | Research paper | Conference/journal-style paper (IMRaD) |
| D2 | ML forecasting model | Predicts cholera/acute watery diarrhea (AWD) risk per district per week/month |
| D3 | Web app + dashboard | Maps, trends, forecasts, scenario testing |
| D4 | LLM layer | Explains forecasts, answers questions over sources, drafts advisories |
| D5 | Zero-shot text classifier | Already scaffolded (`zero_shot.py`); tags news/report text for early signals |
| D6 | Proposal | `proposal.md` |

## 2. Research questions

- **RQ1.** How strongly do rainfall, flooding, and temperature predict cholera/AWD incidence in Bangladesh, and at what time lags?
- **RQ2.** Does adding flood and climate features improve forecasts over a seasonal baseline?
- **RQ3.** Can an LLM layer make model outputs understandable and actionable to non-technical users without introducing unsupported claims?
- **RQ4 (policy).** Where are predicted high-risk districts relative to existing World Bank-supported flood and WASH investments? Reference programs: RIVER (US$500M, approved 2022; 14 flood-prone districts; 500+ multipurpose flood shelters with WASH facilities) and the 2025 flood-recovery financing (US$270M; 79 multipurpose flood shelters).

### Hypotheses (testable; a null result is still reportable)
- **H1.** Lagged rainfall and flood features reduce forecast error relative to a seasonal-naive baseline.
- **H2.** Non-linear tree-based models (XGBoost, Random Forest) outperform linear/SARIMA baselines.
- **H3.** SHAP and lag analysis show rainfall importance concentrated at lags consistent with the 0-8 week range reported in earlier studies.
- **H4.** A RAG-grounded LLM produces fewer unsupported claims than the same model without retrieval.

## 3. Scope decisions (decide early, then freeze)

- **Country:** Bangladesh first (best data, strongest World Bank link). India is a stretch goal only.
- **Spatial unit:** district (64) or division (8) depending on data granularity.
- **Temporal unit:** weekly if data allows, otherwise monthly.
- **Target:** one of (a) cholera confirmed cases, (b) AWD/diarrhea cases as a proxy, (c) binary "outbreak/high-risk" flag. **Cholera-specific data is sparse and underreported**, so (b) or (c) is the realistic choice. State this limitation openly: the paper must state the case definition used, discuss misclassification, and include a sensitivity analysis by target definition (confirmed vs. AWD).

## 4. Data sources (verify access and licensing for each)

| Type | Candidate sources |
|---|---|
| Health outcomes | Bangladesh DGHS / IEDCR surveillance, icddr,b publications and datasets, Bangladesh Bureau of Statistics (yearly district counts; finer data likely need a request), WHO cholera reports and Global Health Observatory |
| Rainfall | CHIRPS, GPM IMERG, ERA5 |
| Temperature, humidity | ERA5 / ERA5-Land |
| Flooding | GloFAS, Copernicus/Sentinel-1 flood extents, Global Flood Database |
| Sea level / salinity (coastal) | Published salinity maps, Copernicus marine data |
| Population, exposure | WorldPop, census |
| WASH / infrastructure | DHS and MICS surveys (water and sanitation access) |
| Investment | World Bank Projects and Operations API |
| Text signals | News articles, WHO Disease Outbreak News, ReliefWeb |

**Risk:** health data may need a data-sharing request. Start that request in Week 1. Have a fallback (public WHO aggregates, published case counts, or a clearly labelled synthetic/semi-synthetic dataset for demonstrating the system).

## 5. Methodology

### 5.1 Data pipeline
1. Ingest, then clean, then align on district-week/month.
2. Feature engineering: rainfall sums (1- to 8-week lags, since earlier studies report effects out to about 8 weeks), flood extent, temperature anomaly, humidity, population density, WASH access, prior-period cases, season (monsoon flag, week-of-year).
3. Time-aware splits only. **No random shuffling** (at least one published district-level model used a random 70/30 split, which leaks future information).

### 5.2 Models
- **Baselines:** seasonal naive, SARIMA/Prophet.
- **Classical ML:** Random Forest, XGBoost/LightGBM (primary candidates).
- **Deep learning (optional):** LSTM or Temporal Fusion Transformer.
- **Spatial extension (optional):** include neighboring-district features or a graph-based model.
- **Uncertainty:** quantile regression or conformal prediction, so the dashboard shows ranges, not just points.

### 5.3 Evaluation
- Rolling-origin (expanding window) cross-validation.
- Regression: MAE, RMSE. Classification: precision, recall, F1, PR-AUC (outbreaks are rare, so accuracy is misleading).
- Lead-time analysis: skill at 1-, 2-, 4-week horizons (or comparable monthly horizons if the data are monthly).
- Ablation: with vs. without flood/climate features (answers RQ2; tests H1).
- Model comparison: tree-based vs. linear/SARIMA baselines (tests H2).
- Interpretability: SHAP values, lag importance (answers RQ1; tests H3).
- Sensitivity analysis by target definition (confirmed cholera vs. AWD).

### 5.4 LLM layer
- **RAG chatbot** over curated sources (WHO, World Bank ICRs, papers): extend `chatbot.py`. Compare dense, sparse, and hybrid retrieval (hybrid retrieval improved recall in a public health RAG study).
- **Forecast explainer:** structured model output (district, risk, top SHAP drivers, uncertainty) is passed to the LLM, which writes a plain-language summary.
- **Advisory drafting:** suggested actions (e.g., pre-position ORS, target OCV), clearly marked as decision-support, not medical advice. Avoid overstating any single intervention: flood protection does not automatically lower cholera risk (a Matlab study found more cases among case households in embankment-protected areas), and OCV effectiveness in a 2022 Dhaka campaign was 66% overall but showed no evidence of protection in children aged 1-4 in the interim analysis.
- **Guardrails:** answer only from provided context, show citations, state uncertainty, refuse to invent numbers, log prompts and outputs.
- **LLM evaluation (tests H4):** hand-built test set of 40-60 questions, rated for faithfulness (is each claim supported by a cited passage?) and usefulness, ideally by two raters; compare against the no-RAG baseline.

### 5.5 Zero-shot classifier role
Tag incoming news/reports ("flooding", "outbreak", "vaccination") as an extra early-warning feature (e.g., weekly count of outbreak-related articles per region). Use an entailment-based approach (zero-shot classification framed as textual entailment, so no task-specific training data are needed). Test whether weekly regional tag counts add predictive value.

## 6. Web app architecture

```
Data sources -> ETL/pipeline -> Feature store (Parquet/SQLite/Postgres)
                                  |
                       Model training + registry
                                  |
        FastAPI backend (/forecast, /history, /explain, /chat)
                                  |
   Frontend dashboard (React + Vite)  <->  LLM service (Qwen via Ollama + RAG)
```

**Stack (decided):** Python, pandas, scikit-learn, XGBoost, SHAP, FastAPI, React + Vite + Plotly/Leaflet, SQLite, sentence-transformers + ChromaDB, Qwen 2.5 via Ollama (local).

**Dashboard pages**
1. **Overview:** KPIs, current national risk level, latest alerts.
2. **Risk map:** district choropleth with forecast, week selector.
3. **Trends:** cases vs. rainfall/flood timeline, seasonality.
4. **Drivers:** SHAP and feature importance per district.
5. **Scenario tool:** "What if rainfall is +30%?" and see risk change.
6. **Investments overlay:** World Bank projects vs. risk (policy view, RQ4).
7. **Ask the data:** LLM chat with citations.
8. **Methods and limitations:** data sources, model card, disclaimers.

## 7. Paper outline

1. Abstract
2. Introduction (problem, gap, contributions)
3. Related work (climate-cholera links, disease forecasting, LLMs in public health)
4. Data
5. Methods (pipeline, models, LLM layer)
6. Experiments and results (baselines, ablation, lead time, interpretability)
7. System description (web app, LLM evaluation)
8. Discussion (policy implications, World Bank relevance)
9. Limitations and ethics
10. Conclusion and future work

**Possible target venues:** health-informatics or climate-and-health workshops, ML-for-social-good tracks, student conferences. Pick one early so the format and page limit guide the writing.

## 8. Timeline (adjust to your deadline)

| Weeks | Milestones |
|---|---|
| 1 | Freeze scope and RQs, request data access, set up repo, collect 15-20 key papers |
| 2-3 | Data ingestion, cleaning, merged dataset, exploratory analysis |
| 4-5 | Baselines, feature engineering, first ML models, cross-validation |
| 6 | Ablations, lead-time analysis, SHAP, pick final model |
| 7-8 | Backend API, dashboard pages 1-4 |
| 9 | LLM layer (RAG, explainer), dashboard pages 5-8 |
| 10 | LLM evaluation, usability check with 3-5 testers |
| 11-12 | Paper writing and figures, revision, final polish and demo |

Write the paper's related-work and data sections **while** building, not after.

**Success criteria (set before running experiments):** forecasts beat the seasonal baseline on held-out periods; documented drivers and lead-time skill; all 8 dashboard pages functional; at least 90% of RAG test answers rated faithful (adjust after a pilot); a complete paper draft.

## 9. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Cholera data scarce or underreported | Use AWD proxy or outbreak flag, document bias, include sensitivity analysis |
| Data access delays | Start request in week 1, keep fallback dataset |
| Overfitting, small sample | Time-aware CV, simple models first, regularization |
| Spurious climate-health correlations | Lag analysis, ablations, avoid causal claims |
| Evidence concentrated in Dhaka and Matlab, so a national model may not transfer evenly across districts | Report per-district and per-region error, discuss generalization |
| LLM hallucination | RAG with citations, structured inputs, refusal rules, evaluation set |
| Misuse as medical or official guidance | Prominent disclaimers, "decision support only" |
| Scope creep (India, deep models, many features) | Freeze scope in week 1, treat extras as stretch goals |

## 10. Ethics and responsible use
- Use aggregated, non-identifiable data only.
- Report uncertainty and known biases (urban/rural reporting differences).
- The tool supports planners and does not replace public health authorities.
- Check each dataset's license and cite properly.

## 11. Repository layout

```
ChoLeRa/
├── plan.md
├── pyproject.toml                  # dependencies & tool config
├── .gitignore
├── .env.example                    # API keys template
├── README.md
├── PaperNProposal/                 # proposal docs
├── data/
│   ├── raw/                        # untouched downloads
│   ├── processed/                  # cleaned parquet files
│   └── boundaries/                 # district GeoJSON/SHP
├── notebooks/                      # EDA, modeling
├── src/
│   ├── config.py                   # paths, constants, env vars
│   ├── pipeline/
│   │   ├── ingest_health.py        # WHO GHO, HDX, DGHS loader
│   │   ├── ingest_climate.py       # CHIRPS (GEE), ERA5 (CDS)
│   │   ├── ingest_flood.py         # GloFAS, Global Flood DB, Sentinel-1
│   │   ├── ingest_text.py          # ReliefWeb, WHO DON
│   │   ├── ingest_worldbank.py     # Projects, Documents, Indicators APIs
│   │   └── clean.py                # standardize, merge, align
│   ├── features/
│   │   └── build_features.py       # lags, anomalies, seasonal encoding
│   ├── models/
│   │   ├── baseline.py             # seasonal naïve, SARIMA, Prophet
│   │   ├── train.py                # XGBoost, RF, time-aware CV
│   │   └── evaluate.py             # metrics, ablation, SHAP
│   └── llm/
│       ├── rag.py                  # RAG pipeline with Qwen
│       ├── explainer.py            # forecast → plain-language
│       └── guardrails.py           # citations, refusal, logging
├── app/
│   ├── api/
│   │   └── main.py                 # FastAPI backend
│   └── dashboard/                  # React + Vite frontend
├── sources/                        # text corpus for RAG
├── paper/figures/
├── zero_shot.py                    # entailment-based classifier
├── chatbot.py                      # RAG chatbot CLI
└── tests/
```

## 12. Immediate next steps
1. Freeze: country, spatial/temporal unit, target variable.
2. Send data-access requests (DGHS/IEDCR/icddr,b) and download open climate data.
3. Build the first merged dataset and a seasonal-naive baseline.
4. Start the reference list.

---

## 13. Progress tracker

### Decisions finalized
- **Dashboard:** React + Vite + Plotly/Leaflet (polished path)
- **LLM:** Qwen 2.5 via Ollama (local — free, private, no rate limits)
- **Database:** SQLite initially
- **GEE:** Account and API available

### Data sources researched ✅
All 20+ real datasets identified with exact URLs, APIs, and access methods:
- Health: WHO GHO API, HDX cholera dashboard, DGHS/IEDCR (formal request), icddr,b
- Rainfall: CHIRPS via GEE, GPM IMERG via NASA GES DISC
- Temperature/humidity: ERA5 via Copernicus CDS API
- Flooding: GloFAS (CDS), Global Flood Database (GEE), Sentinel-1 SAR (GEE)
- Population: WorldPop gridded data
- WASH: MICS (64 districts), DHS, JMP
- Investment: World Bank Projects/Documents/Indicators APIs
- Text signals: ReliefWeb API v2, WHO DON API
- Boundaries: HDX, GADM, GitHub GeoJSON repos

### Repository scaffolding

| Component | Status |
|---|---|
| `pyproject.toml` (all deps) | ✅ Done |
| `.gitignore`, `.env.example`, `README.md` | ✅ Done |
| Directory structure | ✅ Done |
| `src/config.py` | ✅ Done |
| `src/pipeline/ingest_health.py` | ✅ Done |
| `src/pipeline/ingest_climate.py` | ✅ Done |
| `src/pipeline/ingest_flood.py` | ✅ Done |
| `src/pipeline/ingest_text.py` | ✅ Done |
| `src/pipeline/ingest_worldbank.py` | ✅ Done |
| `src/pipeline/ingest_population.py` | ✅ Done |
| `src/pipeline/ingest_wash.py` | ✅ Done |
| `src/pipeline/generate_synthetic_benchmark.py` | ✅ Done |
| `src/pipeline/clean.py` | ✅ Done |
| `src/features/build_features.py` | ✅ Done |
| `src/models/baseline.py` | ✅ Done |
| `src/models/train.py` | ✅ Done |
| `src/models/evaluate.py` | ✅ Done |
| `src/llm/rag.py` | ✅ Done |
| `src/llm/explainer.py` | ✅ Done |
| `src/llm/guardrails.py` | ✅ Done |
| `app/api/main.py` (FastAPI) | ✅ Done |
| `app/dashboard/` (React + Vite) | ✅ Done |
| `zero_shot.py` | ✅ Done |
| `chatbot.py` | ✅ Done |
| `tests/test_pipeline.py` (13/13 passing) | ✅ Done |
| `sources/` RAG knowledge corpus | ✅ Done |
| `data/data_request_*.md` (formal letters) | ✅ Done |
| `MODELS_TRAINING_GUIDE.md` | ✅ Done |