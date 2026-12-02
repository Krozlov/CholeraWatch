const API_BASE = '/api';

export async function fetchHealth() {
  try {
    const res = await fetch('/health');
    return await res.json();
  } catch (err) {
    return { status: 'offline', error: err.message };
  }
}

export async function fetchDistricts() {
  try {
    const res = await fetch(`${API_BASE}/districts`);
    if (!res.ok) throw new Error('Failed to fetch districts');
    return await res.json();
  } catch (err) {
    console.warn('API error:', err);
    // No fabricated districts: an empty list makes the UI show its offline state.
    return { districts: [], error: err.message, offline: true };
  }
}

export async function fetchHistory(district = null, year = null) {
  try {
    const params = new URLSearchParams();
    if (district) params.append('district', district);
    if (year) params.append('year', year);
    const res = await fetch(`${API_BASE}/history?${params.toString()}`);
    return await res.json();
  } catch (err) {
    return { data: [], error: err.message };
  }
}

export async function runForecast(district, leadWeeks = 4) {
  try {
    const res = await fetch(`${API_BASE}/forecast`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ district, lead_weeks: leadWeeks })
    });
    return await res.json();
  } catch (err) {
    return { error: err.message };
  }
}

export async function sendChatMessage(question) {
  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question })
    });
    return await res.json();
  } catch (err) {
    return {
      answer: "Could not connect to FastAPI / Ollama service. Please ensure the backend server and Ollama are running.",
      sources: [],
      error: err.message
    };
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
