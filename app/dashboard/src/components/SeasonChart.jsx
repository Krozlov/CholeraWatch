import React from 'react';

const LEVEL_FILL = { low: 'var(--bar-low)', moderate: 'var(--bar-moderate)', elevated: 'var(--bar-elevated)', peak: 'var(--bar-peak)' };
const INITIAL = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'];

/** The cholera year: typical cases for each calendar month, highlighting the months ahead. */
export default function SeasonChart({ cycle, highlight = [] }) {
  const W = 640, H = 230, L = 30, R = 10, T = 26, B = 34;
  const max = Math.max(...cycle.map((c) => c.typical_cases), 1);
  const bw = (W - L - R) / 12;
  const y = (v) => T + (1 - v / max) * (H - T - B);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto' }} role="img"
      aria-label="Typical cholera cases by calendar month at icddr,b Dhaka, 2011 to 2021">
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} stroke="var(--border)" />
      {cycle.map((c, i) => {
        const x = L + i * bw + bw * 0.18, w = bw * 0.64, on = highlight.includes(c.month);
        return (
          <g key={c.month}>
            <rect x={x} y={y(c.typical_cases)} width={w} height={H - B - y(c.typical_cases)} rx="7"
              fill={LEVEL_FILL[c.level]} stroke={on ? 'var(--text-main)' : 'none'} strokeWidth={on ? 2 : 0}>
              <title>{`${c.month_name}: about ${c.typical_cases} cases (${c.level})`}</title>
            </rect>
            <text x={x + w / 2} y={y(c.typical_cases) - 7} textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--text-muted)">{c.typical_cases}</text>
            <text x={x + w / 2} y={H - B + 18} textAnchor="middle" fontSize="12" fontWeight={on ? 800 : 600}
              fill={on ? 'var(--text-main)' : 'var(--ink-soft)'}>{INITIAL[i]}</text>
          </g>
        );
      })}
    </svg>
  );
}
