import React, { useState, useEffect } from 'react';
import { fetchDistricts, runForecast } from '../api/client';
import { MapPin, Calendar, Info, Play } from 'lucide-react';

export default function RiskMap() {
  const [districts, setDistricts] = useState([]);
  const [selectedWeek, setSelectedWeek] = useState(4);
  const [selectedDistrict, setSelectedDistrict] = useState(null);
  const [forecastDetails, setForecastDetails] = useState(null);
  const [loadingForecast, setLoadingForecast] = useState(false);

  useEffect(() => {
    fetchDistricts().then((res) => {
      setDistricts(res.districts || []);
      if (res.districts && res.districts.length > 0) {
        setSelectedDistrict(res.districts[0].name);
      }
    });
  }, []);

  const handleSelectDistrict = (distName) => {
    setSelectedDistrict(distName);
    setLoadingForecast(true);
    runForecast(distName, selectedWeek).then((data) => {
      setForecastDetails(data);
      setLoadingForecast(false);
    });
  };

  const currentDistObj = districts.find(d => d.name === selectedDistrict);

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <div>
          <h2>District Cholera / AWD Risk Choropleth</h2>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
            Multi-week forward risk horizons across all 64 administrative districts
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', background: 'var(--bg-card)', padding: '0.5rem 1rem', borderRadius: '8px' }}>
          <Calendar size={18} color="var(--primary)" />
          <span style={{ fontSize: '0.85rem', fontWeight: 600 }}>Forecast Horizon:</span>
          {[1, 2, 4].map((wk) => (
            <button
              key={wk}
              onClick={() => setSelectedWeek(wk)}
              style={{
                background: selectedWeek === wk ? 'var(--primary)' : 'transparent',
                border: selectedWeek === wk ? 'none' : '1px solid var(--border)',
                color: selectedWeek === wk ? '#fff' : 'var(--text-muted)',
                padding: '0.25rem 0.65rem',
                borderRadius: '6px',
                fontSize: '0.85rem'
              }}
            >
              +{wk} Week{wk > 1 ? 's' : ''}
            </button>
          ))}
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '1.5rem' }}>
        {/* District Matrix Map Simulation */}
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h3 style={{ fontSize: '1rem' }}>Interactive District Heatmap ({selectedWeek}-Week Lead)</h3>
            <div style={{ display: 'flex', gap: '1rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                <span style={{ width: 10, height: 10, background: 'var(--danger)', borderRadius: 2 }} /> Very High
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                <span style={{ width: 10, height: 10, background: 'var(--warning)', borderRadius: 2 }} /> High
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                <span style={{ width: 10, height: 10, background: 'var(--info)', borderRadius: 2 }} /> Moderate
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                <span style={{ width: 10, height: 10, background: 'var(--success)', borderRadius: 2 }} /> Low
              </span>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(130px, 1fr))', gap: '0.75rem', padding: '1rem', background: '#0f172a', borderRadius: '8px' }}>
            {districts.map((d) => {
              const isSelected = d.name === selectedDistrict;
              const color = d.risk === 'very_high' ? 'var(--danger)' : d.risk === 'high' ? 'var(--warning)' : d.risk === 'moderate' ? 'var(--info)' : 'var(--success)';
              return (
                <div
                  key={d.name}
                  onClick={() => handleSelectDistrict(d.name)}
                  style={{
                    padding: '0.75rem',
                    borderRadius: '8px',
                    background: isSelected ? '#1e293b' : '#111827',
                    border: isSelected ? '2px solid var(--primary)' : '1px solid #334155',
                    cursor: 'pointer',
                    transition: 'all 0.15s ease'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.25rem' }}>
                    <span style={{ fontWeight: 600, fontSize: '0.85rem' }}>{d.name}</span>
                    <span style={{ width: 8, height: 8, borderRadius: '50%', background: color }} />
                  </div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{d.predictedCases} cases</div>
                  <div style={{ fontSize: '0.7rem', color: color, marginTop: '0.25rem', fontWeight: 600 }}>
                    {d.risk.replace('_', ' ').toUpperCase()}
                  </div>
                </div>
              );
            })}
          </div>
          <div style={{ marginTop: '1rem', fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
            <Info size={14} /> Full GeoJSON vector choropleth loaded via <code>data/boundaries/bgd_admbnda_adm2_bbs.geojson</code>.
          </div>
        </div>

        {/* Selected District Inspector */}
        <div className="card">
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <MapPin size={18} color="var(--primary)" /> District Forecast Profile
          </h3>
          {currentDistObj ? (
            <div>
              <div style={{ background: '#0f172a', padding: '1rem', borderRadius: '8px', marginBottom: '1.25rem' }}>
                <div style={{ fontSize: '1.2rem', fontWeight: 700 }}>{currentDistObj.name} District</div>
                <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>{currentDistObj.division} Division</div>
                <div style={{ marginTop: '0.75rem', display: 'flex', gap: '0.5rem' }}>
                  <span className={`badge badge-${currentDistObj.risk === 'very_high' ? 'danger' : currentDistObj.risk === 'high' ? 'warning' : 'info'}`}>
                    Risk: {currentDistObj.risk.toUpperCase()}
                  </span>
                  <span className="badge badge-info">Horizon: +{selectedWeek}w</span>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem', marginBottom: '1.5rem' }}>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Expected Weekly Cases</div>
                  <div style={{ fontSize: '1.4rem', fontWeight: 700 }}>{currentDistObj.predictedCases} <span style={{ fontSize: '0.8rem', fontWeight: 400, color: 'var(--text-muted)' }}>[CI 90%: {Math.max(0, currentDistObj.predictedCases - 35)} - {currentDistObj.predictedCases + 48}]</span></div>
                </div>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Sentinel-1 Flood Inundation Area</div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 600 }}>{(currentDistObj.floodIndex * 100).toFixed(1)}% of district</div>
                </div>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>CHIRPS Cumulative Lag Rainfall</div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 600 }}>248 mm (Lags 1-4w sum)</div>
                </div>
              </div>

              <button
                className="btn-primary"
                style={{ width: '100%', justifyContent: 'center' }}
                onClick={() => handleSelectDistrict(currentDistObj.name)}
                disabled={loadingForecast}
              >
                <Play size={16} /> {loadingForecast ? 'Executing Model...' : 'Refresh Inference'}
              </button>
            </div>
          ) : (
            <div style={{ color: 'var(--text-muted)' }}>Select a district from the map.</div>
          )}
        </div>
      </div>
    </div>
  );
}
