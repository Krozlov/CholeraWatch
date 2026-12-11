import React from 'react';

/** Simple labelled bar chart. data: [{label, value, title}] */
export default function BarChart({ data, color = 'var(--sky)', unit = '', height = 220, width = 600, highlight }) {
  const W = width, H = height, L = 8, R = 8, T = 20, B = 26;
  const maxV = Math.max(1, ...data.map((d) => d.value));
  const bw = (W - L - R) / data.length;
  const y = (v) => T + (1 - v / maxV) * (H - T - B);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" style={{ width: '100%', height: 'auto' }}>
      <line x1={L} x2={W - R} y1={H - B} y2={H - B} stroke="#475569" />
      {data.map((d, i) => (
        <g key={d.label}>
          <rect x={L + i * bw + bw * 0.15} y={y(d.value)} width={bw * 0.7} height={H - B - y(d.value)} rx="3"
            fill={highlight && highlight(d) ? color : '#64748b'} opacity={highlight && !highlight(d) ? 0.7 : 1}>
            <title>{d.title || `${d.label}: ${d.value.toFixed(1)}${unit}`}</title>
          </rect>
          {data.length <= 12 && (
            <text x={L + i * bw + bw / 2} y={y(d.value) - 5} textAnchor="middle" fontSize="11" fill="var(--text-main)">
              {d.value >= 100 ? d.value.toFixed(0) : d.value.toFixed(1)}
            </text>
          )}
          {(data.length <= 12 || i % 2 === 0) && (
            <text x={L + i * bw + bw / 2} y={H - 8} textAnchor="middle" fontSize="11" fill="var(--text-muted)">{d.label}</text>
          )}
        </g>
      ))}
    </svg>
  );
}
