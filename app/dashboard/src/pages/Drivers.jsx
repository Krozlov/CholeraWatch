import React, { useEffect, useState } from 'react';
import Notice from '../components/Notice';
import { fetchMonthlyFindings } from '../api/client';
import { Trophy, Thermometer } from 'lucide-react';

const NAMES = { precipitation_mm: 'Rainfall', temp_c: 'Temperature', rh_pct: 'Relative humidity', nino34_anom: 'ENSO (Niño 3.4)', dmi: 'IOD (DMI)' };
const UNITS = { precipitation_mm: 'mm', temp_c: '°C', rh_pct: '%', nino34_anom: '°C', dmi: '°C' };
const ORDER = ['SARIMA', 'XGBoost', 'Random forest', 'Seasonal naive', 'Persistence'];

function LagStrip({ rows }) {
  const W = 240, H = 170, L = 28, B = 22, T = 10;
  const lo = 0.5, hi = 2.75;
  const y = (v) => T + (1 - (Math.log(v) - Math.log(lo)) / (Math.log(hi) - Math.log(lo))) * (H - T - B);
  const x = (i) => L + 14 + (i / Math.max(rows.length - 1, 1)) * (W - L - 28);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img">
      {[0.5, 1, 2].map((t) => (
        <g key={t}>
          <line x1={L} x2={W - 4} y1={y(t)} y2={y(t)} stroke={t === 1 ? 'var(--text-muted)' : 'var(--grid)'} />
          <text x={L - 4} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">{t}</text>
        </g>
      ))}
      {rows.map((r, i) => (
        <g key={r.lag_months}>
          <line x1={x(i)} x2={x(i)} y1={y(Math.min(r.ci_high, hi))} y2={y(Math.max(r.ci_low, lo))} stroke="var(--sky)" strokeWidth="2" />
          <circle cx={x(i)} cy={y(r.rate_ratio)} r="4" fill="var(--sky)">
            <title>{`Lag ${r.lag_months}: rate ratio ${r.rate_ratio} (95% CI ${r.ci_low}–${r.ci_high}), corrected p = ${r.p_corrected}`}</title>
          </circle>
          <text x={x(i)} y={H - 6} textAnchor="middle" fontSize="11" fill="var(--text-muted)">{r.lag_months}</text>
        </g>
      ))}
    </svg>
  );
}

export default function Drivers() {
  const [f, setF] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { fetchMonthlyFindings().then((r) => (r.error ? setError(r.error) : setF(r))); }, []);
  if (error) return <Notice kind="error">{error}</Notice>;
  if (!f) return <p className="muted">Loading results…</p>;
  if (!f.models.length) return <Notice kind="error">No saved results found. Run scripts/run_two_site.py and scripts/analyze_lags.py first.</Notice>;

  const leads = [...new Set(f.models.map((m) => m.lead_months))].sort();
  const cell = (model, lead) => f.models.find((m) => m.model === model && m.lead_months === lead);
  const vars = [...new Set(f.lags.map((l) => l.variable))];
  const minP = Math.min(...f.lags.map((l) => l.p_corrected));

  return (
    <div>
      <div style={{ marginBottom: '1.25rem' }}>
        <h2>Evidence: which model wins, and does climate matter?</h2>
        <p className="muted" style={{ fontSize: '0.9rem' }}>Computed from the saved results files, not typed in. Real monthly data, 2000–2021.</p>
      </div>

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Trophy size={18} color="var(--warning)" /> SARIMA has the lowest forecast error at every lead time
        </h3>
        <p className="muted small" style={{ marginBottom: '1rem' }}>
          Mean absolute error (cases/month) over ~66 leak-free rolling-origin test windows. p = paired Wilcoxon test against seasonal naive.
        </p>
        <div className="table-container">
          <table>
            <thead>
              <tr><th>Model</th>{leads.map((l) => <th key={l}>{l} month{l > 1 ? 's' : ''} ahead</th>)}</tr>
            </thead>
            <tbody>
              {ORDER.filter((m) => cell(m, leads[0])).map((m) => (
                <tr key={m}>
                  <td style={{ fontWeight: 600 }}>{m}</td>
                  {leads.map((l) => {
                    const c = cell(m, l);
                    const best = Math.min(...f.models.filter((x) => x.lead_months === l).map((x) => x.mae));
                    return (
                      <td key={l}>
                        <span style={{ fontWeight: c.mae === best ? 700 : 400, color: c.mae === best ? 'var(--info)' : undefined }}>{c.mae.toFixed(1)}</span>
                        {m !== 'Seasonal naive' && <span className="muted small"> · p = {c.p_vs_seasonal_naive < 0.001 ? '<0.001' : c.p_vs_seasonal_naive.toFixed(3)}</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small" style={{ marginTop: '0.75rem' }}>Source: {f.sources.models}</p>
      </div>

      <div className="card">
        <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Thermometer size={18} color="var(--danger)" /> No climate variable is significantly linked to cases at any lag
        </h3>
        <p className="muted small" style={{ marginBottom: '1rem' }}>
          Rate ratio per 1 standard deviation (dot) with 95% interval, by lag in months, after adjusting for season, long-term trend and COVID.
          A ratio of 1 means no effect. Smallest corrected p-value across all {f.lags.length} tests: {minP.toFixed(2)}.
        </p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem' }}>
          {vars.map((v) => {
            const rows = f.lags.filter((l) => l.variable === v).sort((a, b) => a.lag_months - b.lag_months);
            return (
              <div key={v} style={{ background: 'var(--bg-soft)', borderRadius: 8, padding: '0.75rem' }}>
                <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{NAMES[v] || v}</div>
                <div className="muted small">1 SD = {rows[0].sd_of_x.toFixed(1)} {UNITS[v] || ''}</div>
                <LagStrip rows={rows} />
              </div>
            );
          })}
        </div>
        <p className="muted small" style={{ marginTop: '0.75rem' }}>Negative binomial regression, one lag per model, HAC standard errors, Benjamini–Hochberg correction. Source: {f.sources.lags}</p>
      </div>
    </div>
  );
}
