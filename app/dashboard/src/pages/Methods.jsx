import React, { useEffect, useState } from 'react';
import { BookOpen, Database, Shield, AlertTriangle } from 'lucide-react';
import { fetchHealth } from '../api/client';

function Section({ icon: Icon, title, children }) {
  return (
    <div className="card">
      <h3 style={{ marginBottom: '0.75rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
        <Icon size={18} color="var(--primary)" /> {title}
      </h3>
      {children}
    </div>
  );
}

export default function Methods() {
  const [health, setHealth] = useState({ status: 'offline' });

  useEffect(() => {
    fetchHealth().then(setHealth);
  }, []);

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <h2>Methods, Data Sources & Limitations</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
          Proposal §6–7 and progress report evaluation design (H1–H4)
        </p>
      </div>

      <div className="grid-kpi" style={{ marginBottom: '1.5rem' }}>
        <div className="card">
          <div className="kpi-title" style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <Database size={16} /> Data mode
          </div>
          <div className="kpi-value">Open-access (WHO / HDX / NASA)</div>
          <div className="kpi-sub">District-week panel; DGHS/IEDCR weekly AWD when shared</div>
        </div>
        <div className="card">
          <div className="kpi-title">Validation</div>
          <div className="kpi-value">Rolling-origin CV</div>
          <div className="kpi-sub">Lead times 1, 2, 4 weeks — no random shuffling</div>
        </div>
        <div className="card">
          <div className="kpi-title">API status</div>
          <div className="kpi-value">{health.status === 'ok' ? 'Online' : 'Offline'}</div>
          <div className="kpi-sub">FastAPI + hybrid RAG chatbot</div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
        <Section icon={BookOpen} title="Models (H2)">
          <ul style={{ lineHeight: 1.7, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
            <li>Baselines: seasonal naive, SARIMA</li>
            <li>Primary: XGBoost + Random Forest</li>
            <li>Drivers: TreeSHAP + rainfall lags 1–8 weeks (H3)</li>
          </ul>
        </Section>

        <Section icon={Shield} title="LLM layer (H4)">
          <ul style={{ lineHeight: 1.7, color: 'var(--text-muted)', fontSize: '0.9rem' }}>
            <li>Hybrid RAG: dense + sparse retrieval</li>
            <li>Qwen via Ollama; citation guardrails</li>
            <li>Zero-shot entailment text signals (BART-MNLI)</li>
          </ul>
        </Section>
      </div>

      <div className="card" style={{ marginTop: '1.5rem', borderColor: 'var(--warning)' }}>
        <h3 style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <AlertTriangle size={18} color="var(--warning)" /> Disclaimer
        </h3>
        <p style={{ color: 'var(--text-muted)', lineHeight: 1.7 }}>
          Decision support only — not medical or official epidemiological guidance. Cholera is under-reported;
          AWD proxies introduce bias. Validate all outputs with public health authorities.
        </p>
      </div>
    </div>
  );
}
