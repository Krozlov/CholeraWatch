const API_BASE = '/api';

export async function fetchHealth() {
  try {
    const res = await fetch('/health');
    return await res.json();
  } catch (err) {
    return { status: 'offline', error: err.message };
  }
}

export async function sendChatMessage(question) {
  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question })
    });
    const body = await res.json();
    if (!res.ok) return { answer: null, sources: [], error: body.detail || `HTTP ${res.status}` };
    return body;
  } catch (err) {
    return { answer: null, sources: [], error: 'Could not reach the API. Start it with: uvicorn app.api.main:app --port 8000' };
  }
}

export async function fetchWorldBankProjects() {
  try {
    const res = await fetch(`${API_BASE}/worldbank`);
    return await res.json();
  } catch (err) {
    return { projects: [], error: err.message };
  }
}

async function getJson(path) {
  try {
    const res = await fetch(path);
    const body = await res.json();
    if (!res.ok) return { error: body.detail || `HTTP ${res.status}` };
    return body;
  } catch (err) {
    return { error: 'Backend unreachable: start the FastAPI server (uvicorn app.api.main:app --port 8000).' };
  }
}


// ----- Weekly model (icddr,b weekly series, 1996-2024)

export const fetchWeeklyHistory = () => getJson(`${API_BASE}/weekly/history`);
export const fetchWeeklyForecast = () => getJson(`${API_BASE}/weekly/forecast`);
export const fetchWeeklyFindings = () => getJson(`${API_BASE}/weekly/findings`);

// ── Real annual district data (BBS 2017–2020) ────────────────

export const fetchDistrictAnnual = (year) =>
  getJson(`${API_BASE}/district-annual${year ? `?year=${year}` : ''}`);
export const fetchBoundaries = () => getJson(`${API_BASE}/boundaries`);

export async function fetchLiveOutlook(months = 3) {
  try {
    const res = await fetch(`${API_BASE}/live/outlook?months=${months}`);
    const body = await res.json();
    if (!res.ok) return { error: body.detail || `Server error ${res.status}` };
    return body;
  } catch (err) {
    return { error: `Cannot reach the CholeraWatch server (${err.message}).` };
  }
}
