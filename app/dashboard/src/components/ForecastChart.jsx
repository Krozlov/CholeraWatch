import React, { useState } from 'react';

/**
 * Observed monthly cases, out-of-sample backtest and forecast with interval.
 * months: [{date:'YYYY-MM', cases, backtest_pred}], forecast: [{month, predicted_cases, lower, upper}]
 */
export default function ForecastChart({ months, forecast, showLast = 72 }) {
  const [hover, setHover] = useState(null);
  const obs = months.slice(-showLast);
  const fc = forecast || [];
  const points = [
    ...obs.map((m) => ({ key: m.date, kind: 'obs', actual: m.cases, backtest: m.backtest_pred })),
    ...fc.map((f) => ({ key: f.month, kind: 'fc', pred: f.predicted_cases, lower: f.lower, upper: f.upper })),
  ];
  const W = 900, H = 300, L = 48, R = 16, T = 16, B = 40;
  const n = points.length;
  const x = (i) => L + (i / Math.max(n - 1, 1)) * (W - L - R);
  const maxV = Math.max(10, ...points.map((p) => Math.max(p.actual ?? 0, p.backtest ?? 0, p.upper ?? 0)));
  const step = maxV > 100 ? 50 : maxV > 40 ? 20 : 10;
  const top = Math.ceil(maxV / step) * step;
  const y = (v) => T + (1 - v / top) * (H - T - B);
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  const path = (sel) => points.map((p, i) => [i, sel(p)]).filter(([, v]) => v != null)
    .map(([i, v], k) => `${k ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(' ');
  const lastObs = obs.length - 1;
  const band = fc.length
    ? [`M${x(lastObs)} ${y(obs[lastObs].cases)}`,
       ...fc.map((f, j) => `L${x(lastObs + 1 + j)} ${y(f.upper)}`),
       ...fc.slice().reverse().map((f, j) => `L${x(n - 1 - j)} ${y(f.lower)}`), 'Z'].join(' ')
    : '';
  const fcLine = fc.length
    ? [`M${x(lastObs)} ${y(obs[lastObs].cases)}`, ...fc.map((f, j) => `L${x(lastObs + 1 + j)} ${y(f.predicted_cases)}`)].join(' ')
    : '';
  const yearTicks = points.map((p, i) => [p, i]).filter(([p]) => p.key.endsWith('-01'));
  const h = hover != null ? points[hover] : null;

  return (
    <div style={{ position: 'relative' }}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Monthly confirmed cholera cases with backtest and forecast" style={{ width: '100%', height: 'auto' }}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const px = ((e.clientX - r.left) / r.width) * W;
          const i = Math.round(((px - L) / (W - L - R)) * (n - 1));
          setHover(i >= 0 && i < n ? i : null);
        }}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--grid)" />
            <text x={L - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">{t}</text>
          </g>
        ))}
        {yearTicks.map(([p, i]) => (
          <text key={p.key} x={x(i)} y={H - 18} textAnchor="middle" fontSize="11" fill="var(--text-muted)">{p.key.slice(0, 4)}</text>
        ))}
        {fc.length > 0 && <rect x={x(lastObs)} y={T} width={W - R - x(lastObs)} height={H - T - B} fill="var(--sky)" opacity="0.06" />}
        {band && <path d={band} fill="var(--sky)" opacity="0.18" />}
        <path d={path((p) => p.actual)} fill="none" stroke="#5f7489" strokeWidth="1.6" />
        <path d={path((p) => p.backtest)} fill="none" stroke="#f59e0b" strokeWidth="1.6" strokeDasharray="5 4" />
        {fcLine && <path d={fcLine} fill="none" stroke="var(--sky)" strokeWidth="2.2" />}
        {fc.map((f, j) => <circle key={f.month} cx={x(lastObs + 1 + j)} cy={y(f.predicted_cases)} r="4" fill="var(--sky)" stroke="var(--bg-card)" strokeWidth="2" />)}
        {h && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#64748b" />}
      </svg>
      {h && (
        <div className="chart-tip" style={{ left: `${(x(hover) / W) * 100}%` }}>
          <div style={{ fontWeight: 600 }}>{h.key}</div>
          {h.kind === 'obs' ? (
            <>
              <div>Observed: {h.actual} cases</div>
              {h.backtest != null && <div>Backtest forecast: {h.backtest.toFixed(1)}</div>}
            </>
          ) : (
            <>
              <div>Forecast: {h.pred.toFixed(1)} cases</div>
              <div>90% interval: {h.lower.toFixed(0)}–{h.upper.toFixed(0)}</div>
            </>
          )}
        </div>
      )}
      <div className="legend">
        <span><i style={{ background: '#5f7489' }} />Observed cases</span>
        <span><i style={{ background: '#f59e0b' }} />Backtest: 1-month-ahead forecast made without future data</span>
        <span><i style={{ background: 'var(--sky)' }} />Forecast with 90% interval</span>
      </div>
    </div>
  );
}
