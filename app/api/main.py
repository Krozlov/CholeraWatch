# FastAPI backend: weekly model results, live outlook, chatbot, district map and World Bank data.
# Run: uvicorn app.api.main:app --reload --port 8000
import json
import logging
import os
import socket
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config as C  # noqa: E402

logger = logging.getLogger(__name__)

app = FastAPI(title="CholeraWatch API", description="Weekly cholera forecasting and early warning for Dhaka, Bangladesh",
              version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://localhost:3000"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


class ChatRequest(BaseModel):
    question: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict] = []
    refused: bool = False


INSTANCE = os.getenv("INSTANCE_NAME") or socket.gethostname()   # which copy of the API answered (one per container)


@app.middleware("http")
async def served_by(request, call_next):
    # Tag every response with the replica that served it, so load balancing can be seen and measured.
    response = await call_next(request)
    response.headers["X-Served-By"] = INSTANCE
    return response


@app.get("/health/live")
def liveness():
    # Cheap check for Docker and the load balancer: the process is up and can answer.
    return {"status": "ok", "instance": INSTANCE}


@app.get("/health")
def health_check():
    status = "unreachable"
    try:
        import requests
        r = requests.get(f"{C.OLLAMA_HOST}/api/tags", timeout=3)
        if r.ok:
            names = [m.get("name", "") for m in r.json().get("models", [])]
            status = "ok" if any(C.OLLAMA_MODEL.split(":")[0] in n for n in names) else "no_model"
    except Exception:
        pass
    return {"status": "ok", "service": "cholerawatch", "instance": INSTANCE, "ollama": status,
            "ollama_host": C.OLLAMA_HOST, "ollama_model": C.OLLAMA_MODEL}


# ----- weekly model (results written by run_all.py)

def _weekly(fn: str):
    from cholerawatch import service as ws
    try:
        return getattr(ws, fn)()
    except ws.WeeklyDataMissing as e:
        raise HTTPException(status_code=503, detail=f"Weekly model data not available: {e}")


@app.get("/api/weekly/history")
def weekly_history():
    # Observed weekly cases with weather, plus the 2019-2024 hold-out forecasts and alarms.
    return _weekly("history")


@app.get("/api/weekly/forecast")
def weekly_forecast():
    # Forecasts 1, 2, 4 and 8 weeks after the last observed week, with the recommended alarm.
    return _weekly("forecast")


@app.get("/api/weekly/findings")
def weekly_findings():
    # Benchmark, hold-out test, alarm, warning comparison and climate results.
    return _weekly("findings")


@app.get("/api/live/outlook")
def live_outlook(months: int = 3):
    # Seasonal outlook for the coming months plus the latest weather, ENSO/IOD and river flow.
    from cholerawatch import live
    from cholerawatch.service import WeeklyDataMissing
    try:
        return live.outlook(months)
    except WeeklyDataMissing as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


# ----- chatbot

@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    try:
        from cholerawatch.llm.guardrails import safe_ask
        result = safe_ask(req.question)
    except Exception as e:
        logger.error("Chat error: %s", e)
        raise HTTPException(status_code=500, detail=f"Chat error: {e}")
    return ChatResponse(answer=result["answer"], refused=result.get("refused", False),
                        sources=[{"source": s["source"], "score": s.get("score", 0)} for s in result.get("sources", [])])


# ----- District map and World Bank pages (descriptive, not used by the model)

@app.get("/api/district-annual")
def district_annual(year: int | None = None):
    from cholerawatch import district as ds
    try:
        return ds.districts(year)
    except ds.DistrictDataMissing as e:
        raise HTTPException(status_code=503, detail=f"District data not available: {e}")


@app.get("/api/boundaries")
def district_boundaries():
    path = C.BOUNDARIES / "bgd_adm2_districts.geojson"
    if not path.exists():
        return {"type": "FeatureCollection", "features": [], "message": f"{path.name} not found in data/boundaries"}
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/worldbank")
def worldbank_projects():
    if not C.RAW_WORLDBANK.exists():
        return {"projects": [], "message": "data/raw/worldbank/worldbank_projects_bgd.json not found"}
    projects = json.loads(C.RAW_WORLDBANK.read_text(encoding="utf-8"))
    return {"projects": projects, "count": len(projects)}


# ----- built dashboard (registered last so it never shadows an API route; no-op without a build)

def _mount_dashboard() -> None:
    from app.api.static_dashboard import mount_dashboard
    dist = Path(os.getenv("DASHBOARD_DIST", Path(__file__).resolve().parents[1] / "dashboard" / "dist"))
    if mount_dashboard(app, dist):
        logger.info("Serving dashboard from %s", dist)


_mount_dashboard()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.api.main:app", host=C.API_HOST, port=C.API_PORT, reload=True)
