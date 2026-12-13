import React, { useEffect, useState } from 'react';
import Notice from '../components/Notice';
import { fetchWeeklyFindings } from '../api/client';
import { Trophy, Thermometer, BellRing, ShieldCheck } from 'lucide-react';

const ORDER = ['Ensemble', 'ARIMA', 'Poisson GLM', 'Gradient boosting (FULL)', 'Gradient boosting (AR)', 'Gradient boosting (AR+weather)', 'Gradient boosting (AR+hydro)', 'Moving average', 'Persistence', 'Seasonal naive'];
const rank = (m) => { const i = ORDER.findIndex((o) => m.startsWith(o)); return i < 0 ? 99 : i; };
const fmtP = (p) => (p == null ? '' : p < 0.001 ? '<0.001' : p.toFixed(3));

function LagStrip({ rows }) {
  const W = 240, H = 170, L = 30, B = 22, T = 10;
  const lo = 0.75, hi = 1.5;
  const y = (v) => T + (1 - (Math.log(Math.min(Math.max(v, lo), hi)) - Math.log(lo)) / (Math.log(hi) - Math.log(lo))) * (H - T - B);
  const x = (i) => L + 10 + (i / Math.max(rows.length - 1, 1)) * (W - L - 20);
  const every = rows.length > 10 ? 4 : 1;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img">
      {[0.8, 1, 1.25].map((t) => (
        <g key={t}>
          <line x1={L} x2={W - 4} y1={y(t)} y2={y(t)} stroke={t === 1 ? 'var(--text-muted)' : 'var(--grid)'} />
          <text x={L - 4} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">{t}</text>
        </g>
      ))}
      {rows.map((r, i) => {
        const sig = r.p_corrected != null && r.p_corrected < 0.05;
        const c = sig ? 'var(--danger)' : 'var(--sky)';
        return (
          <g key={r.lag_weeks}>
            <line x1={x(i)} x2={x(i)} y1={y(r.ci_high)} y2={y(r.ci_low)} stroke={c} strokeWidth="2" opacity={sig ? 1 : 0.6} />
            <circle cx={x(i)} cy={y(r.rate_ratio)} r={sig ? 4.5 : 3.5} fill={c}>
              <title>{`Lag ${r.lag_weeks} wk: rate ratio ${r.rate_ratio} (95% CI ${r.ci_low}-${r.ci_high}), corrected p = ${r.p_corrected}`}</title>
            </circle>
            {i % every === 0 && <text x={x(i)} y={H - 6} textAnchor="middle" fontSize="11" fill="var(--text-muted)">{r.lag_weeks}</text>}
          </g>
        );
      })}
    </svg>
  );
}

export default function Drivers() {
  const [f, setF] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { fetchWeeklyFindings().then((r) => (r.error ? setError(r.error) : setF(r))); }, []);
  if (error) return <Notice kind="error">{error}</Notice>;
  if (!f) return <p className="muted">Loading results…</p>;
  if (!f.benchmark) return <Notice kind="error">No saved weekly results found. Run python scripts/weekly/run_all.py first.</Notice>;

  const hs = [...new Set(f.benchmark.map((m) => m.horizon_weeks))].sort((a, b) => a - b);
  const models = [...new Set(f.benchmark.map((m) => m.model))].sort((a, b) => rank(a) - rank(b));
  const cell = (model, h) => f.benchmark.find((m) => m.model === model && m.horizon_weeks === h);
  const exposures = [...new Set((f.associations || []).map((a) => a.exposure))];
  const nSig = (f.associations || []).filter((a) => a.p_corrected < 0.05).length;
  const mainModel = (f.final_test || []).find((r) => r.horizon_weeks === 1)?.model.replace(/^Ensemble \((.*)\)$/, 'ensemble: $1') || 'ensemble';
  const line1 = (f.alarm || []).find((r) => r.horizon_weeks === 1)?.alarm_line;
  const lineTxt = line1 != null ? `${Math.round(line1 * 100)}%` : 'lowered';
  const WARNING_ROWS = [
    ['1. Simple rule', 'Simple rule (no model: alarm if this week is already above the line)'],
    ['Main model, default 50% line', `Main model (${mainModel}), default 50% alarm line`],
    ['2. Main model', `Main model (${mainModel}), ${lineTxt} alarm line`],
    ['3. Onset model only', 'Onset model only (logistic regression), 5% false-alarm line'],
    ['4. Combined', `Combined: onset model (logistic regression, 5%) + main model (ensemble, ${lineTxt})`],
  ];
  const methods = WARNING_ROWS.map(([key, label]) => {
    const m = (f.warning_methods || []).find((x) => x.method.startsWith(key));
    return m && { ...m, label, recommended: key.startsWith('4.') };
  }).filter(Boolean);
  const onset1 = (f.onset_climate || []).filter((r) => r.horizon_weeks === 1);
  const fc1 = (f.forecast_climate || []).filter((r) => r.horizon_weeks === 1);

  return (
    <div>
      <div style={{ marginBottom: '1.25rem' }}>
        <h2>Evidence: which model wins, can it warn, and does climate matter?</h2>
        <p className="muted" style={{ fontSize: '0.9rem' }}>Computed from the saved weekly results files, not typed in. icddr,b Dhaka weekly series, 1996-2024.</p>
      </div>

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Trophy size={18} color="var(--warning)" /> Model selection, 2011-2018
        </h3>
        <p className="muted small" style={{ marginBottom: '1rem' }}>
          Mean absolute error (cases/week) of forecasts made without future data, refitted every year, best setting of each model. The final model was picked here and then tested once on 2019-2024. p = Diebold-Mariano test against persistence. Best per column in bold.
        </p>
        <div className="table-container">
          <table>
            <thead>
              <tr><th>Model</th>{hs.map((h) => <th key={h}>{h} week{h > 1 ? 's' : ''} ahead</th>)}</tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={m}>
                  <td style={{ fontWeight: 600 }}>{m}</td>
                  {hs.map((h) => {
                    const c = cell(m, h);
                    if (!c) return <td key={h} className="muted">-</td>;
                    const best = Math.min(...f.benchmark.filter((x) => x.horizon_weeks === h).map((x) => x.mae));
                    return (
                      <td key={h}>
                        <span style={{ fontWeight: c.mae === best ? 700 : 400, color: c.mae === best ? 'var(--info)' : undefined }}>{c.mae.toFixed(2)}</span>
                        {c.p_vs_persistence != null && <span className="muted small"> · p = {fmtP(c.p_vs_persistence)}</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted small" style={{ marginTop: '0.75rem' }}>Source: {f.sources.benchmark}</p>
      </div>

      {f.final_test && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <ShieldCheck size={18} color="var(--success)" /> Strict hold-out test, 2019-2024
          </h3>
          <p className="muted small" style={{ marginBottom: '1rem' }}>
            Each model was chosen and tuned on data up to 2018 only, then frozen. Similar training and test error means no overfitting.
          </p>
          <div className="table-container">
            <table>
              <thead><tr><th>Ahead</th><th>Chosen model</th><th>Train MAE</th><th>Test MAE</th><th>Test R²</th><th>80% / 90% coverage</th><th>Outbreak AUC</th></tr></thead>
              <tbody>
                {f.final_test.map((r) => (
                  <tr key={r.horizon_weeks}>
                    <td style={{ fontWeight: 600 }}>{r.horizon_weeks} wk</td>
                    <td className="small">{r.model}</td>
                    <td>{r.mae_train.toFixed(2)}</td>
                    <td style={{ fontWeight: 700 }}>{r.mae_test.toFixed(2)}</td>
                    <td>{r.r2_test.toFixed(2)}</td>
                    <td>{Math.round(100 * r.coverage80)}% / {Math.round(100 * r.coverage90)}%</td>
                    <td>{r.outbreak_auc.toFixed(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small" style={{ marginTop: '0.75rem' }}>Source: {f.sources.final_test}</p>
        </div>
      )}

      {methods.length > 0 && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <BellRing size={18} color="var(--danger)" /> Early warning, one week ahead, 2019-2024
          </h3>
          <p className="muted small" style={{ marginBottom: '1rem' }}>
            An outbreak week is above the 90th percentile of the previous 5 years. Alarm lines were set on 2011-2018 so that a missed outbreak, the costliest error, is rare.
          </p>
          <div className="table-container">
            <table>
              <thead><tr><th>Warning system</th><th>Caught</th><th>Missed</th><th>False alarms</th><th>Quiet, correct</th><th>False alarm weeks / year</th><th>Outbreak starts warned</th></tr></thead>
              <tbody>
                {methods.map((m) => (
                  <tr key={m.method} style={m.recommended ? { background: 'var(--bg-soft)', boxShadow: 'inset 3px 0 0 var(--primary)' } : undefined}>
                    <td style={{ fontWeight: 600 }}>
                      {m.label}
                      {m.recommended && <span className="badge badge-info" style={{ marginLeft: '0.4rem' }}>Recommended</span>}
                    </td>
                    <td>{m.tp}</td>
                    <td style={{ color: 'var(--danger)', fontWeight: 600 }}>{m.fn}</td>
                    <td>{m.fp}</td>
                    <td>{m.tn}</td>
                    <td>{m.false_alarm_weeks_per_year.toFixed(1)}</td>
                    <td>{m.outbreak_starts_warned} of {m.outbreaks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small" style={{ marginTop: '0.75rem' }}>
            The default 50% line misses more outbreak weeks; the {lineTxt} line was chosen on 2011-2018 to catch at least 80% of them. Outbreak starts are the hardest part; most are still not warned in advance. Source: {f.sources.warning_methods}
          </p>
        </div>
      )}

      {exposures.length > 0 && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Thermometer size={18} color="var(--danger)" /> Weather is linked to cases, but adds little to forecasts
          </h3>
          <p className="muted small" style={{ marginBottom: '1rem' }}>
            Rate ratio (dot) with 95% interval by lag in weeks, after adjusting for season, trend and COVID. 1 means no effect.
            Red: significant after Benjamini-Hochberg correction ({nSig} of {f.associations.length} tests).
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem' }}>
            {exposures.map((e) => {
              const rows = f.associations.filter((a) => a.exposure === e).sort((a, b) => a.lag_weeks - b.lag_weeks);
              return (
                <div key={e} style={{ background: 'var(--bg-soft)', borderRadius: 8, padding: '0.75rem' }}>
                  <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{e}</div>
                  <div className="muted small">{rows[0].unit}</div>
                  <LagStrip rows={rows} />
                </div>
              );
            })}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem', marginTop: '1.25rem' }}>
            {fc1.length > 0 && (
              <div>
                <h4 style={{ marginBottom: '0.5rem' }}>Adding climate to the 1-week forecast</h4>
                <table>
                  <thead><tr><th>Added</th><th>MAE change</th><th>p</th></tr></thead>
                  <tbody>
                    {fc1.map((r) => (
                      <tr key={r.added}><td>{r.added}</td><td>{r.change_pct > 0 ? '+' : ''}{r.change_pct}%</td><td>{fmtP(r.p_value)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {onset1.length > 0 && (
              <div>
                <h4 style={{ marginBottom: '0.5rem' }}>Adding climate to outbreak-start warning</h4>
                <table>
                  <thead><tr><th>Features</th><th>AUC</th><th>Change vs cases only</th></tr></thead>
                  <tbody>
                    {onset1.map((r) => (
                      <tr key={r.features}><td>{r.features}</td><td>{r.auc.toFixed(3)}</td><td>{r.features === 'cases only' ? '-' : `${r.auc_change_vs_cases_only > 0 ? '+' : ''}${r.auc_change_vs_cases_only.toFixed(3)}`}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <p className="muted small" style={{ marginTop: '0.75rem' }}>
            Negative binomial regression, one lag per model. Sources: {f.sources.associations}{f.sources.onset_climate ? `, ${f.sources.onset_climate}` : ''}
          </p>
        </div>
      )}
    </div>
  );
}
