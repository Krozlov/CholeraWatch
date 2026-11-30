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
    console.warn('API error, returning fallback:', err);
    return {
      districts: [
        { name: 'Dhaka', division: 'Dhaka', risk: 'high', predictedCases: 215, floodIndex: 0.62 },
        { name: 'Sylhet', division: 'Sylhet', risk: 'very_high', predictedCases: 380, floodIndex: 0.89 },
        { name: 'Sunamganj', division: 'Sylhet', risk: 'very_high', predictedCases: 410, floodIndex: 0.94 },
        { name: 'Kurigram', division: 'Rangpur', risk: 'high', predictedCases: 190, floodIndex: 0.78 },
        { name: 'Chattogram', division: 'Chattogram', risk: 'moderate', predictedCases: 85, floodIndex: 0.45 },
        { name: 'Khulna', division: 'Khulna', risk: 'low', predictedCases: 25, floodIndex: 0.22 },
        { name: 'Barishal', division: 'Barishal', risk: 'moderate', predictedCases: 95, floodIndex: 0.51 },
        { name: 'Rajshahi', division: 'Rajshahi', risk: 'low', predictedCases: 30, floodIndex: 0.18 }
      ]
    };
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
