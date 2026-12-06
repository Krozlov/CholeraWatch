import React, { useEffect, useState } from 'react';
import StatCard from '../components/StatCard';
import { fetchDistricts, runForecast } from '../api/client';
import { AlertTriangle, Droplets, CloudRain, ShieldCheck } from 'lucide-react';

export default function Overview() {
  const [districts, setDistricts] = useState([]);
  const [forecast, setForecast] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchDistricts().then((res) => {
      if (res.offline || res.error) {
        setError('Backend unreachable — start the FastAPI server to load live data.');
        return;
      }
      const list = res.districts || [];
      setDistricts(list);
      if (list.length > 0) {
        runForecast(list[0].name, 4).then(setForecast);
      }
    });
  }, []);

  const highRiskCount = districts.filter(d => d.risk === 'high' || d.risk === 'very_high').length;
  const isSynthetic = forecast?.data_source === 'synthetic_benchmark';
  const horizonMismatch = forecast && forecast.horizon_matched === false;
  const topDistrict = districts[0];

  return (
    <div>
      {(isSynthetic || error) && (
        <div style={{
          marginBottom: '1rem',
          padding: '0.85rem 1rem',
          borderRadius: '8px',
          borderLeft: '4px solid var(--warning)',
          background: '#0f172a',
          fontSize: '0.85rem',
        }}>
          {error || 'Showing synthetic benchmark data. Forecasts here are a pipeline demonstration, not real-world cholera predictions.'}
        </div>
      )}

      <div className="grid-kpi">
        <StatCard
          title="National Risk Status"
          value={districts.length === 0 ? '—' : highRiskCount > 12 ? 'ELEVATED' : highRiskCount > 4 ? 'GUARDED' : 'LOW'}
          subtext={
            districts.length === 0
              ? 'No data loaded'
              : `${highRiskCount} of ${districts.length} districts at high or very-high risk`
          }
          badge={districts.length === 0 ? 'No data' : 'Model-derived'}
          badgeType={districts.length === 0 ? 'info' : highRiskCount > 12 ? 'danger' : 'success'}
        />
        <StatCard
          title="Highest-Risk District"
          value={topDistrict ? topDistrict.name : '—'}
          subtext={topDistrict ? `${topDistrict.division} Division · ${topDistrict.predictedCases} projected cases` : 'No data loaded'}
          badge={topDistrict ? topDistrict.risk.replace('_', ' ').toUpperCase() : 'No data'}
          badgeType={topDistrict && topDistrict.risk === 'very_high' ? 'danger' : 'warning'}
        />
        <StatCard
          title="Forecast Horizon"
          value={forecast ? `+${forecast.lead_weeks} wk` : '—'}
          subtext={
            forecast
              ? horizonMismatch
                ? `Active model trained for ${forecast.model_horizon_weeks}w (horizon mismatch)`
                : `Model: ${forecast.model_name}`
              : 'No model loaded'
          }
          badge={forecast ? (forecast.model_name || 'model') : 'No model'}
          badgeType={horizonMismatch ? 'warning' : 'info'}
        />
        <StatCard
          title="Data Provenance"
          value={
            forecast?.data_source === 'synthetic_benchmark'
              ? 'Synthetic'
              : forecast?.data_source === 'observed'
                ? 'Observed'
                : '—'
          }
          subtext={
            forecast?.data_source === 'synthetic_benchmark'
              ? 'Pipeline demo only — not real surveillance'
              : forecast?.data_source === 'observed'
                ? 'Real ingested panel'
                : 'No panel loaded'
          }
          badge={forecast?.data_source === 'observed' ? 'Validated' : 'Demo'}
          badgeType={forecast?.data_source === 'observed' ? 'success' : 'warning'}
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
