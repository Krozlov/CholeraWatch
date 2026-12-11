import React, { useEffect, useState } from 'react';
import { BookOpen, Database, Shield, AlertTriangle, CloudSun, Map } from 'lucide-react';
import { fetchHealth } from '../api/client';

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
  useEffect(() => { fetchHealth().then(setHealth); }, []);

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
          <div className="kpi-sub">264 months, 2000–2021, 8,222 confirmed cases (Das et al., 2023)</div>
        </div>
        <div className="card">
          <div className="kpi-title">Validation</div>
          <div className="kpi-value">Rolling-origin CV</div>
          <div className="kpi-sub">66–67 test windows; gap equal to the lead; no shuffling</div>
        </div>
        <div className="card">
          <div className="kpi-title">Server</div>
          <div className="kpi-value">{health.status === 'ok' ? 'Online' : 'Offline'}</div>
          <div className="kpi-sub">FastAPI + Qwen 2.5 chatbot</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '1rem' }}>
        <Section icon={BookOpen} title="Forecasting models">
          <li>Nine approaches compared: seasonal naive, persistence, SARIMA, SARIMAX, ETS, Prophet, XGBoost, Random Forest, LSTM</li>
          <li>SARIMA is the most accurate and gives the best uncertainty scores; it powers the Model page</li>
          <li>Climate inputs and machine learning did not improve forecasts on this monthly series</li>
        </Section>
        <Section icon={CloudSun} title="Outlook and live conditions">
          <li>The Outlook shows the typical cases for each calendar month in 2011–2021, like a weather normal</li>
          <li>Rainfall and temperature (NASA POWER), El Niño and Indian Ocean Dipole (NOAA), and river flow (GloFAS) are refreshed daily</li>
          <li>Conditions are for awareness: they do not change the outlook</li>
        </Section>
        <Section icon={Shield} title="Chatbot">
          <li>Answers only from curated documents, the project findings and the model's forecast, with citations</li>
          <li>Hybrid search (keyword + meaning); Qwen 2.5 via Ollama; refuses personal medical or financial advice</li>
          <li>On 104 test questions: 90% correct behaviour with sources, 43% without</li>
        </Section>
        <Section icon={Map} title="District data (demo pages)">
          <li>Open data: HDX boundaries, BBS population, WHO national counts, NASA POWER by district</li>
          <li>Public district cholera counts exist only as annual totals for 2017–2020, too few to forecast weekly</li>
          <li>Demo pages therefore use a synthetic 64-district panel and are labelled as demos</li>
        </Section>
      </div>

      <div className="card" style={{ marginTop: '1rem', borderColor: '#f6e2b0', background: '#fffaf0' }}>
        <h3 style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <AlertTriangle size={18} color="var(--warning)" /> Disclaimer
        </h3>
        <p className="muted" style={{ lineHeight: 1.7 }}>
          Decision support only, not medical or official epidemiological guidance. Counts come from a 2% sample of
          hospital patients in Dhaka and end in 2021; cholera is under-reported. Validate all outputs with public health authorities.
        </p>
      </div>
    </div>
  );
}
