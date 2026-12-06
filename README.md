# CholeraWatch 🌊🦠

**Machine Learning Forecasting of Flood-Driven Cholera Risk in Bangladesh, with an LLM Decision-Support Layer**

> Predicting cholera/AWD outbreaks by combining satellite-derived climate and flood data with health surveillance records, powered by explainable ML models and a RAG-grounded Qwen chatbot.

## Real data (open access)

The project uses **downloaded public datasets**, not mock panels. Build `data/raw/` and `data/processed/` with:

```bash
# Boundaries, WHO/HDX health, BBS population, World Bank indicators (~minutes)
python -m src.pipeline.ingest_open_access --skip-climate

# District-week climate from NASA POWER at HDX centroids (~30–45 min for 64 districts)
python -m src.pipeline.ingest_nasa_power

# Merge to district-week panel for modeling
python -m src.pipeline.clean
```

| File | Source |
|------|--------|
| `data/boundaries/bgd_adm2_districts.geojson` | HDX `cod-ab-bgd` |
| `data/raw/who_gho_cholera_bgd.csv` | WHO GHO OData |
| `data/raw/who_cholera_dashboard.csv` | WHO / HDX cholera dashboard |
| `data/raw/bgd_admpop_adm2_2022.csv` | HDX BBS 2022 ADM2 population |
| `data/raw/nasa_power_weekly_district.csv` | NASA POWER API |
| `data/raw/public_bbs_waterborne_2017_2020/Model.data.AHC.xlsx` | Published annual district waterborne-disease counts, BBS-derived |
| `data/raw/worldbank_*` | World Bank APIs |

The public disease workbook has cholera counts by district for 2017–2020 (annual, not weekly). The cleaning pipeline joins these observed annual outcomes only to matching years; it does not distribute the outcome over weeks. The WHO country totals remain national context, never district labels. The 2018–2024 climate data and 2017–2020 health labels therefore overlap only for 2018–2020.

```bash
python -m src.pipeline.ingest_open_access --skip-climate
python -m src.pipeline.clean
```

The resulting panel can be inspected by annual `district`/`year`. The existing weekly training command intentionally rejects this dataset: four annual observations per district are insufficient for valid weekly forecasting or rolling-origin evaluation. DGHS/IEDCR weekly AWD data still requires a formal data request (`data/data_request_*.md`).

## Quick Start

### 1. Clone & Install

```bash
git clone <repo-url>
cd ChoLeRa
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e ".[dev]"
```

### 2. Set Up Environment

```bash
copy .env.example .env
# Fill in your API keys (CDS, Earthdata, GEE)
```

### 3. Qwen via Ollama (NGW GPU server)

Qwen is **not** installed locally on Windows. It runs on the NGW host (`qwen2.5:14b` is already pulled there). Forward Ollama to your machine before using the chatbot or `/api/chat`:

```bash
# Git Bash / WSL (keep this terminal open)
./scripts/ngw-tunnel.sh
```

Verify: `curl http://localhost:11434/api/tags` should list `qwen2.5:14b`.

Build the RAG index once (or copy `chroma_db/` from the server):

```bash
python chatbot.py --build-index
```

### 4. Run Backend

```bash
uvicorn app.api.main:app --reload --port 8000
```

### 5. Run Dashboard

```bash
cd app/dashboard
npm install
npm run dev
```

## Architecture

```
Data Sources ──► ETL/Pipeline ──► Feature Store (Parquet/SQLite)
                                        │
                              Model Training + Registry
                                        │
              FastAPI Backend (/forecast, /history, /explain, /chat)
                                        │
         React Dashboard (Plotly/Leaflet)  ◄──►  LLM Service (Qwen RAG)
```

## Data Sources

| Type | Source | Access |
|------|--------|--------|
| Health outcomes | WHO GHO, HDX, DGHS/IEDCR | API / request |
| Rainfall | CHIRPS (GEE), GPM IMERG | GEE / NASA |
| Temperature | ERA5 (Copernicus CDS) | API |
| Flooding | GloFAS, Global Flood DB, Sentinel-1 | CDS / GEE |
| Population | WorldPop | Download |
| WASH | MICS, DHS, JMP | Registration |
| Investment | World Bank APIs | Open |
| Text signals | ReliefWeb, WHO DON | API |

## Repository Structure

```
ChoLeRa/
├── data/               Raw, processed data & boundaries
├── notebooks/          EDA and modeling notebooks
├── src/                Python source (pipeline, features, models, LLM)
├── app/api/            FastAPI backend
├── app/dashboard/      React + Vite frontend
├── sources/            Text corpus for RAG chatbot
├── paper/              Research paper & figures
├── tests/              Automated tests
├── zero_shot.py        Entailment-based text classifier
└── chatbot.py          RAG chatbot CLI
```

## Research Questions

- **RQ1.** How strongly do rainfall, flooding, and temperature predict cholera/AWD incidence?
- **RQ2.** Does adding flood/climate features improve forecasts over a seasonal baseline?
- **RQ3.** Can an LLM layer make outputs understandable without unsupported claims?
- **RQ4.** Where are high-risk districts relative to World Bank investments?

## License

MIT

## Disclaimer

This tool is for **decision support only** and does not replace public health authorities. All outputs should be validated by domain experts before use in policy decisions.
