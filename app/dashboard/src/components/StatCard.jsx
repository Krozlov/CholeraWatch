import React from 'react';

export default function StatCard({ title, value, subtext, badge, badgeType = 'info' }) {
  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div className="kpi-title">{title}</div>
        {badge && <span className={`badge badge-${badgeType}`}>{badge}</span>}
      </div>
      <div className="kpi-value">{value}</div>
      {subtext && <div className="kpi-sub">{subtext}</div>}
    </div>
  );
}
