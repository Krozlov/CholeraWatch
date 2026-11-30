import React, { useEffect, useState } from 'react';
import StatCard from '../components/StatCard';
import { fetchDistricts } from '../api/client';
import { AlertTriangle, Droplets, CloudRain, ShieldCheck } from 'lucide-react';

export default function Overview() {
  const [districts, setDistricts] = useState([]);

  useEffect(() => {
    fetchDistricts().then((res) => setDistricts(res.districts || []));
  }, []);

  const highRiskCount = districts.filter(d => d.risk === 'high' || d.risk === 'very_high').length;

  return (
    <div>
      <div className="grid-kpi">
        <StatCard
          title="National Risk Status"
          value="ELEVATED"
          subtext="Monsoon flood surge in NE division"
          badge="High Alert"
          badgeType="danger"
        />
        <StatCard
          title="High-Risk Districts"
          value={`${highRiskCount} / 64`}
          subtext="Sylhet, Sunamganj, Kurigram leading"
          badge="+2 from last week"
          badgeType="warning"
        />
        <StatCard
          title="30-Day Mean Rainfall"
          value="342 mm"
          subtext="18% above seasonal baseline (CHIRPS)"
          badge="Anomaly High"
          badgeType="info"
        />
        <StatCard
          title="Model Forecast Skill"
          value="0.84 PR-AUC"
          subtext="XGBoost 4-week lead (Rolling CV)"
          badge="Validated"
          badgeType="success"
        />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '1.5rem', marginBottom: '1.5rem' }}>
        <div className="card">
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <AlertTriangle size={20} color="var(--warning)" /> Priority District Watchlist (Week 38)
          </h3>
          <div className="table-container">
            <table>
              <thead>
                <tr>
                  <th>District</th>
                  <th>Division</th>
                  <th>Risk Tier</th>
                  <th>Predicted AWD Cases</th>
                  <th>Flood Exposure Index</th>
                </tr>
              </thead>
              <tbody>
                {districts.map((d) => (
                  <tr key={d.name}>
                    <td style={{ fontWeight: 600 }}>{d.name}</td>
                    <td style={{ color: 'var(--text-muted)' }}>{d.division}</td>
                    <td>
                      <span className={`badge badge-${d.risk === 'very_high' ? 'danger' : d.risk === 'high' ? 'warning' : 'info'}`}>
                        {d.risk.replace('_', ' ').toUpperCase()}
                      </span>
                    </td>
                    <td style={{ fontWeight: 700 }}>{d.predictedCases}</td>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <div style={{ width: '100px', height: '8px', background: '#334155', borderRadius: '4px', overflow: 'hidden' }}>
                          <div style={{ width: `${d.floodIndex * 100}%`, height: '100%', background: d.floodIndex > 0.7 ? 'var(--danger)' : 'var(--primary)' }} />
                        </div>
                        <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{(d.floodIndex * 100).toFixed(0)}%</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginBottom: '1rem' }}>Active Advisory Bulletins</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div style={{ padding: '0.85rem', background: '#0f172a', borderRadius: '8px', borderLeft: '4px solid var(--danger)' }}>
              <div style={{ fontWeight: 600, fontSize: '0.9rem', marginBottom: '0.25rem' }}>Sylhet & Sunamganj Inundation</div>
              <div style={{ fontSize: '0.825rem', color: 'var(--text-muted)' }}>
                Surma and Kushiyara river discharge at 95th percentile. AWD transmission probability increased by 2.4x.
              </div>
            </div>
            <div style={{ padding: '0.85rem', background: '#0f172a', borderRadius: '8px', borderLeft: '4px solid var(--warning)' }}>
              <div style={{ fontWeight: 600, fontSize: '0.9rem', marginBottom: '0.25rem' }}>Kurigram Brahmaputra Surge</div>
              <div style={{ fontSize: '0.825rem', color: 'var(--text-muted)' }}>
                Downstream inundation expected within 5-7 days. Preposition ORS and clean water purification tablets.
              </div>
            </div>
            <div style={{ padding: '0.85rem', background: '#0f172a', borderRadius: '8px', borderLeft: '4px solid var(--info)' }}>
              <div style={{ fontWeight: 600, fontSize: '0.9rem', marginBottom: '0.25rem' }}>RIVER Project Shelter Status</div>
              <div style={{ fontSize: '0.825rem', color: 'var(--text-muted)' }}>
                World Bank supported multipurpose shelters operational in 14 target districts with solar WASH filtration.
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
