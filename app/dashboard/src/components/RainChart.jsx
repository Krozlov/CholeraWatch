import React from 'react';

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Rainfall in the last 12 complete months against the 2000–2021 normal for each month. */
export default function RainChart({ months }) {
  const W = 420, H = 230, L = 34, R = 8, T = 16, B = 34;
  const max = Math.max(...months.flatMap((m) => [m.rainfall_mm, m.rainfall_normal_mm]), 1);
  const step = max > 400 ? 200 : 100;
  const top = Math.ceil(max / step) * step;
  const bw = (W - L - R) / months.length;
  const y = (v) => T + (1 - v / top) * (H - T - B);
  const ticks = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
        aria-label="Monthly rainfall at Dhaka in the last 12 months compared with normal">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--grid)" />
            <text x={L - 6} y={y(t) + 4} textAnchor="end" fontSize="10" fill="var(--ink-soft)">{t}</text>
          </g>
        ))}
        {months.map((m, i) => {
          const x = L + i * bw + bw * 0.2, w = bw * 0.6, mo = Number(m.month.slice(5)) - 1;
          return (
            <g key={m.month}>
              <rect x={x} y={y(m.rainfall_mm)} width={w} height={H - B - y(m.rainfall_mm)} rx="4" fill="var(--bar-rain)">
                <title>{`${MON[mo]} ${m.month.slice(0, 4)}: ${m.rainfall_mm} mm (normal ${m.rainfall_normal_mm} mm)`}</title>
              </rect>
              <line x1={x - 3} x2={x + w + 3} y1={y(m.rainfall_normal_mm)} y2={y(m.rainfall_normal_mm)} stroke="var(--line-normal)" strokeWidth="2.5" strokeLinecap="round" />
              <text x={x + w / 2} y={H - B + 16} textAnchor="middle" fontSize="10" fill="var(--ink-soft)">{MON[mo][0]}</text>
            </g>
          );
        })}
      </svg>
      <div className="legend">
        <span><i style={{ background: 'var(--bar-rain)', height: 10 }} />Rainfall (mm)</span>
        <span><i style={{ background: 'var(--line-normal)' }} />Normal, 2000–2021</span>
      </div>
    </div>
  );
}
