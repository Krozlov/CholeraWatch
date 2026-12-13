import React, { useState } from 'react';

// Weekly hold-out chart: observed cases, 1-week-ahead forecast with 80% band, outbreak line, alarm ticks and the live forecast.
export default function WeeklyForecastChart({ backtest, forecast }) {
  const [hover, setHover] = useState(null);
  const fc = forecast || [];
  const points = [
    ...backtest.map((w) => ({ key: w.week, kind: 'bt', ...w })),
    ...fc.map((f) => ({ key: f.week, kind: 'fc', forecast: f.expected_cases, lo80: f.interval80[0], hi80: f.interval80[1], outbreak_line: f.outbreak_line, h: f.horizon_weeks })),
  ];
  const W = 900, H = 320, L = 44, R = 16, T = 16, B = 52;
  const t0 = new Date(points[0].key).getTime();
  const t1 = new Date(points.at(-1).key).getTime();
  const x = (k) => L + ((new Date(k).getTime() - t0) / Math.max(t1 - t0, 1)) * (W - L - R);
  const maxV = Math.max(10, ...points.map((p) => Math.max(p.observed ?? 0, p.hi80 ?? 0, p.outbreak_line ?? 0)));
  const step = maxV > 100 ? 25 : maxV > 40 ? 10 : 5;
  const top = Math.ceil(maxV / step) * step;
  const y = (v) => T + (1 - v / top) * (H - T - B);
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  const line = (rows, sel) => rows.filter((p) => sel(p) != null).map((p, k) => `${k ? 'L' : 'M'}${x(p.key).toFixed(1)} ${y(sel(p)).toFixed(1)}`).join(' ');
  const bt = points.filter((p) => p.kind === 'bt');
  const band = [...bt.map((p, k) => `${k ? 'L' : 'M'}${x(p.key).toFixed(1)} ${y(p.hi80).toFixed(1)}`),
    ...bt.slice().reverse().map((p) => `L${x(p.key).toFixed(1)} ${y(p.lo80).toFixed(1)}`), 'Z'].join(' ');
  const lastBt = bt.at(-1);
  const fcPts = points.filter((p) => p.kind === 'fc');
  const fcBand = fcPts.length ? [`M${x(lastBt.key)} ${y(lastBt.observed)}`, ...fcPts.map((p) => `L${x(p.key)} ${y(p.hi80)}`),
    ...fcPts.slice().reverse().map((p) => `L${x(p.key)} ${y(p.lo80)}`), 'Z'].join(' ') : '';
  const fcLine = fcPts.length ? [`M${x(lastBt.key)} ${y(lastBt.observed)}`, ...fcPts.map((p) => `L${x(p.key)} ${y(p.forecast)}`)].join(' ') : '';
  const years = [...new Set(points.map((p) => p.key.slice(0, 4)))];
  const alarmY = H - B + 10;
  const h = hover != null ? points[hover] : null;

  return (
    <div style={{ position: 'relative' }}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Weekly cholera cases with one-week-ahead forecasts, outbreak line and alarms" style={{ width: '100%', height: 'auto' }}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const px = ((e.clientX - r.left) / r.width) * W;
          let best = null, d = Infinity;
          points.forEach((p, i) => { const dd = Math.abs(x(p.key) - px); if (dd < d) { d = dd; best = i; } });
          setHover(d < 20 ? best : null);
        }}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--grid)" />
            <text x={L - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--text-muted)">{t}</text>
          </g>
        ))}
        {years.map((yr) => {
          const first = points.find((p) => p.key.startsWith(yr));
          return <text key={yr} x={x(first.key)} y={H - 8} textAnchor="start" fontSize="11" fill="var(--text-muted)">{yr}</text>;
        })}
        {fcPts.length > 0 && <rect x={x(lastBt.key)} y={T} width={W - R - x(lastBt.key)} height={H - T - B} fill="var(--sky)" opacity="0.06" />}
        <path d={band} fill="var(--sky)" opacity="0.15" />
        <path d={line(bt, (p) => p.outbreak_line)} fill="none" stroke="var(--danger)" strokeWidth="1.2" strokeDasharray="3 3" />
        <path d={line(bt, (p) => p.observed)} fill="none" stroke="#5f7489" strokeWidth="1.6" />
        <path d={line(bt, (p) => p.forecast)} fill="none" stroke="#f59e0b" strokeWidth="1.6" />
        {fcBand && <path d={fcBand} fill="var(--sky)" opacity="0.22" />}
        {fcLine && <path d={fcLine} fill="none" stroke="var(--sky)" strokeWidth="2.2" />}
        {fcPts.map((p) => <circle key={p.key} cx={x(p.key)} cy={y(p.forecast)} r="4" fill="var(--sky)" stroke="var(--bg-card)" strokeWidth="2" />)}
        {bt.filter((p) => p.above_normal).map((p) => <rect key={`o${p.key}`} x={x(p.key) - 1.5} y={alarmY - 6} width="3" height="5" fill="var(--danger)" />)}
        {bt.filter((p) => p.recommended_alarm ?? p.alarm).map((p) => <rect key={`a${p.key}`} x={x(p.key) - 1.5} y={alarmY + 1} width="3" height="5" fill="#8b5cf6" />)}
        {h && <line x1={x(h.key)} x2={x(h.key)} y1={T} y2={H - B} stroke="#64748b" />}
      </svg>
      {h && (
        <div className="chart-tip" style={{ left: `${(x(h.key) / W) * 100}%` }}>
          <div style={{ fontWeight: 600 }}>Week of {h.key}</div>
          {h.kind === 'bt' ? (
            <>
              <div>Observed: {h.observed} cases{h.above_normal ? ' (outbreak week)' : ''}</div>
              <div>Forecast a week earlier: {h.forecast.toFixed(1)} (80%: {h.lo80}-{h.hi80})</div>
              <div>Outbreak line: {h.outbreak_line} · chance {Math.round(100 * h.p_above_normal)}%</div>
              <div>Alarm: {(h.recommended_alarm ?? h.alarm) ? 'on' : 'off'}</div>
            </>
          ) : (
            <>
              <div>Forecast {h.h} week{h.h > 1 ? 's' : ''} ahead: {h.forecast.toFixed(1)} cases</div>
              <div>80% interval: {h.lo80}-{h.hi80}</div>
            </>
          )}
        </div>
      )}
      <div className="legend">
        <span><i style={{ background: '#5f7489' }} />Observed cases</span>
        <span><i style={{ background: '#f59e0b' }} />Forecast made one week earlier, with 80% band</span>
        <span><i style={{ background: 'var(--danger)' }} />Outbreak line (dashed) and real outbreak weeks (lower ticks)</span>
        <span><i style={{ background: '#8b5cf6' }} />Weeks the recommended alarm was on (lower ticks)</span>
        {fcPts.length > 0 && <span><i style={{ background: 'var(--sky)' }} />Forecast after the data end</span>}
      </div>
    </div>
  );
}
