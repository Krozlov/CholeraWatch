import React, { useState } from 'react';
import { TrendingUp, Filter } from 'lucide-react';

export default function Trends() {
  const [selectedMetric, setSelectedMetric] = useState('cases');

  // Simulated multi-week seasonal comparison
  const weeks = Array.from({ length: 20 }, (_, i) => `W${i + 25}`);
  const casesHistorical = [120, 140, 160, 210, 290, 380, 420, 480, 510, 470, 390, 310, 240, 190, 160, 140, 130, 115, 95, 90];
  const rainfall = [45, 60, 95, 140, 210, 260, 310, 290, 240, 180, 110, 80, 50, 40, 30, 25, 20, 15, 10, 8];
  const floodExtent = [5, 7, 12, 19, 28, 35, 42, 45, 40, 32, 22, 14, 9, 6, 5, 4, 3, 3, 2, 2];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <div>
          <h2>Historical Trends & Bimodal Seasonality</h2>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
            Multi-year seasonal synchrony between monsoon precipitation, GloFAS river discharge, and cholera surges
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          {['cases', 'rainfall', 'flood'].map((m) => (
            <button
              key={m}
              onClick={() => setSelectedMetric(m)}
              style={{
                background: selectedMetric === m ? 'var(--primary)' : 'var(--bg-card)',
                color: selectedMetric === m ? '#fff' : 'var(--text-muted)',
                border: '1px solid var(--border)',
                padding: '0.4rem 0.85rem',
                borderRadius: '6px',
                fontSize: '0.85rem',
                textTransform: 'capitalize'
              }}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <TrendingUp size={18} color="var(--primary)" /> Seasonal Wave Synchronization (Weeks 25 - 44)
        </h3>

        {/* Visual Line Curve / Area Representation */}
        <div style={{ background: '#0f172a', padding: '1.5rem', borderRadius: '8px', minHeight: '260px', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end' }}>
          <div style={{ display: 'flex', alignItems: 'flex-end', gap: '8px', height: '180px', width: '100%' }}>
            {weeks.map((wk, idx) => {
              const val = selectedMetric === 'cases' ? casesHistorical[idx] : selectedMetric === 'rainfall' ? rainfall[idx] : floodExtent[idx];
              const maxVal = selectedMetric === 'cases' ? 550 : selectedMetric === 'rainfall' ? 350 : 50;
              const heightPct = (val / maxVal) * 100;
              const barColor = selectedMetric === 'cases' ? '#f43f5e' : selectedMetric === 'rainfall' ? '#0284c7' : '#06b6d4';

              return (
                <div key={wk} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', height: '100%', justifyContent: 'flex-end' }}>
                  <div
                    title={`${wk}: ${val}`}
                    style={{
                      width: '100%',
                      height: `${heightPct}%`,
                      background: barColor,
                      borderRadius: '4px 4px 0 0',
                      transition: 'height 0.3s ease'
                    }}
                  />
                  <span style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginTop: '6px' }}>{wk}</span>
                </div>
              );
            })}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '1rem', paddingTop: '0.75rem', borderTop: '1px solid #1e293b', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            <span>Pre-Monsoon Phase</span>
            <span style={{ color: 'var(--warning)', fontWeight: 600 }}>Monsoon Peak Surge (Weeks 31-36)</span>
            <span>Post-Monsoon Wave</span>
          </div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1.25rem' }}>
        <div className="card">
          <h4>Bimodal Cholera Seasonality</h4>
          <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: '0.5rem' }}>
            Bangladesh exhibits two distinct epidemiological peaks per calendar year: the summer peak driven by ambient temperatures and water scarcity (April–May), followed by the larger monsoon flood peak (August–October).
          </p>
        </div>
        <div className="card">
          <h4>Multi-Week Lag Dynamics</h4>
          <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: '0.5rem' }}>
            Empirical cross-correlation indicates a 3 to 6-week lag between extreme precipitation events (CHIRPS) and hospital AWD admissions at icddr,b surveillance sites, providing a critical window for intervention.
          </p>
        </div>
        <div className="card">
          <h4>Pre-Monsoon vs Flood Mechanics</h4>
          <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: '0.5rem' }}>
            Early summer cases stem from high pathogen concentration in shrinking water reserves; late monsoon cases arise from sewage overflow and contamination of tube wells during inundation.
          </p>
        </div>
      </div>
    </div>
  );
}
