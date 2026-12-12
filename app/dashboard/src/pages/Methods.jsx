import React, { useEffect, useState } from 'react';
import { BookOpen, Database, Shield, AlertTriangle, CloudSun, Map } from 'lucide-react';
import { fetchHealth, fetchWeeklyHistory } from '../api/client';

function Section({ icon: Icon, title, children }) {
  return (
    <div className="card">
      <h3 style={{ marginBottom: '0.75rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
        <Icon size={18} color="var(--primary)" /> {title}
      </h3>
      <ul style={{ lineHeight: 1.7, color: 'var(--text-muted)', fontSize: '0.9rem', paddingLeft: '1.1rem' }}>{children}</ul>
    </div>
  );
}

export default function Methods() {
  const [health, setHealth] = useState({ status: 'offline' });
  const [weekly, setWeekly] = useState(null);
  useEffect(() => { fetchHealth().then(setHealth); fetchWeeklyHistory().then((r) => !r.error && setWeekly(r)); }, []);
  const total = weekly ? weekly.weeks.reduce((s, w) => s + w.cases, 0).toLocaleString('en-US') : null;

  return (
    <div>
      <div style={{ marginBottom: '1.25rem' }}>
        <h2>Methods, data sources & limitations</h2>
        <p className="muted">How the numbers on this site are made. Full details are in the project report.</p>
      </div>

      <div className="grid-kpi">
        <div className="card">
          <div className="kpi-title" style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}><Database size={16} /> Cholera data</div>
          <div className="kpi-value">icddr,b Dhaka</div>
          <div className="kpi-sub">{weekly ? `${weekly.n_weeks.toLocaleString('en-US')} weeks, ${weekly.first_week.slice(0, 4)}-${weekly.last_week.slice(0, 4)}, ${total} confirmed cases` : 'Weekly series 1996-2024'} (Monir et al., 2026)</div>
        </div>
        <div className="card">
          <div className="kpi-title">Validation</div>
          <div className="kpi-value">Hold-out 2019-2024</div>
          <div className="kpi-sub">Model chosen on 2011-2018 (rolling origin), then frozen and tested once; no shuffling</div>
        </div>
        <div className="card">
          <div className="kpi-title">Server</div>
          <div className="kpi-value">{health.status === 'ok' ? 'Online' : 'Offline'}</div>
          <div className="kpi-sub">FastAPI + Qwen 2.5 chatbot</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '1rem' }}>
        <Section icon={BookOpen} title="Forecasting models">
          <li>Weekly model: persistence, seasonal naive, moving average, Poisson GLM, gradient boosting (4 feature sets), ARIMA with yearly Fourier terms and an ensemble, compared 1, 2, 4 and 8 weeks ahead</li>
          <li>The ensemble (1 week) and ARIMA (2-8 weeks) were chosen on data to 2018 and tested on 2019-2024; they power the Model page</li>
          <li>Early warning: alarm lines chosen on 2011-2018 to catch at least 80% of outbreak weeks; an onset model covers weeks before an outbreak starts</li>
          <li>Weather, river flow and El Niño did not improve forecasts or warnings.</li>
        </Section>
        <Section icon={CloudSun} title="Outlook and live conditions">
          <li>The Outlook shows the typical cases for each calendar month in 2011-2023 (from the weekly series), like a weather normal</li>
          <li>Rainfall and temperature (NASA POWER), El Niño and Indian Ocean Dipole (NOAA), and river flow (GloFAS via Open-Meteo) are refreshed by scripts/update_live.py</li>
          <li>Conditions are for awareness: they do not change the outlook</li>
        </Section>
        <Section icon={Shield} title="Chatbot">
          <li>Answers only from curated documents, the project findings and the model's forecast, with citations</li>
          <li>Hybrid search (keyword + meaning); Qwen 2.5 via Ollama; refuses personal medical or financial advice</li>
          <li>Evaluated on 104 test questions with and without retrieval (scripts/evaluate_rag.py)</li>
        </Section>
        <Section icon={Map} title="District map and World Bank pages">
          <li>District map: confirmed yearly cholera counts for all 64 districts, 2017-2020 (BBS-derived), with cases per 100,000 people</li>
          <li>Only yearly totals are public for districts, too few to forecast, so the map describes past years rather than predicting</li>
          <li>World Bank page: Bangladesh projects from the World Bank Projects API, next to the districts with the most cholera</li>
        </Section>
      </div>

      <div className="card card-warn" style={{ marginTop: '1rem' }}>
        <h3 style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <AlertTriangle size={18} color="var(--warning)" /> Disclaimer
        </h3>
        <p className="muted" style={{ lineHeight: 1.7 }}>
          Decision support only, not medical or official epidemiological guidance. Counts come from a 2% sample of
          hospital patients in Dhaka and end in July 2024; cholera is under-reported. Validate all outputs with public health authorities.
        </p>
      </div>
    </div>
  );
}
