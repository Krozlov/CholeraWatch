import DemoBanner from '../components/DemoBanner';
import React, { useState } from 'react';
import { Sliders, RefreshCw, AlertCircle } from 'lucide-react';

export default function ScenarioTool() {
  const [district, setDistrict] = useState('Sylhet');
  const [rainDelta, setRainDelta] = useState(25); // +25%
  const [floodDelta, setFloodDelta] = useState(30); // +30%
  const [sanitationDelta, setSanitationDelta] = useState(0);

  // Simulated base vs scenario calculation
  const baseCases = 280;
  const simulatedCases = Math.round(
    baseCases * (1 + (rainDelta * 0.008) + (floodDelta * 0.012) - (sanitationDelta * 0.006))
  );
  const diffPct = (((simulatedCases - baseCases) / baseCases) * 100).toFixed(1);

  return (
    <div>
      <DemoBanner>The numbers on this page come from a simple illustrative formula, not from a trained model. In the real data, climate variables did not improve forecasts.</DemoBanner>
      <div style={{ marginBottom: '1.5rem' }}>
        <h2>Counterfactual "What-If" Stress Testing</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
          Simulate climate extremes or sanitation interventions to evaluate prospective case surges or averted burdens
        </p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
        <div className="card">
          <h3 style={{ marginBottom: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Sliders size={18} color="var(--primary)" /> Scenario Parameters
          </h3>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div>
              <label style={{ fontSize: '0.85rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.5rem' }}>
                Select District
              </label>
              <select
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
                style={{ width: '100%', background: 'var(--bg-soft)', border: '1px solid var(--border)', color: '#fff', padding: '0.6rem', borderRadius: '6px' }}
              >
                <option value="Sylhet">Sylhet (High Inundation Risk)</option>
                <option value="Sunamganj">Sunamganj (Haor Wetland Basin)</option>
                <option value="Kurigram">Kurigram (Brahmaputra Floodplain)</option>
                <option value="Dhaka">Dhaka (High Urban Density)</option>
                <option value="Khulna">Khulna (Coastal / Tidal)</option>
              </select>
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '0.4rem' }}>
                <span>Precipitation Anomaly (CHIRPS)</span>
                <span style={{ fontWeight: 700, color: rainDelta >= 0 ? 'var(--danger)' : 'var(--success)' }}>
                  {rainDelta > 0 ? `+${rainDelta}%` : `${rainDelta}%`}
                </span>
              </div>
              <input
                type="range"
                min="-50"
                max="100"
                value={rainDelta}
                onChange={(e) => setRainDelta(Number(e.target.value))}
                style={{ width: '100%' }}
              />
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '0.4rem' }}>
                <span>River Discharge / Inundation Extent (GloFAS)</span>
                <span style={{ fontWeight: 700, color: floodDelta >= 0 ? 'var(--danger)' : 'var(--success)' }}>
                  {floodDelta > 0 ? `+${floodDelta}%` : `${floodDelta}%`}
                </span>
              </div>
              <input
                type="range"
                min="-50"
                max="100"
                value={floodDelta}
                onChange={(e) => setFloodDelta(Number(e.target.value))}
                style={{ width: '100%' }}
              />
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '0.4rem' }}>
                <span>WASH & Safe Sanitation Intervention</span>
                <span style={{ fontWeight: 700, color: 'var(--success)' }}>
                  +{sanitationDelta}% Access
                </span>
              </div>
              <input
                type="range"
                min="0"
                max="50"
                value={sanitationDelta}
                onChange={(e) => setSanitationDelta(Number(e.target.value))}
                style={{ width: '100%' }}
              />
            </div>

            <button
              onClick={() => { setRainDelta(0); setFloodDelta(0); setSanitationDelta(0); }}
              style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.5rem', background: 'var(--border)', border: 'none', color: '#fff', padding: '0.6rem', borderRadius: '6px', fontSize: '0.85rem', marginTop: '0.5rem' }}
            >
              <RefreshCw size={14} /> Reset to Historical Baseline
            </button>
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginBottom: '1.25rem' }}>Projected Epidemiological Impact</h3>

          <div style={{ background: 'var(--bg-soft)', padding: '1.5rem', borderRadius: '8px', marginBottom: '1.25rem', textAlign: 'center' }}>
            <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>Projected Weekly AWD Cases</div>
            <div style={{ fontSize: '2.5rem', fontWeight: 800, color: simulatedCases > baseCases ? 'var(--danger)' : 'var(--success)', margin: '0.5rem 0' }}>
              {simulatedCases}
            </div>
            <div style={{ fontSize: '0.9rem', color: 'var(--text-muted)' }}>
              Baseline: {baseCases} cases ({diffPct >= 0 ? `+${diffPct}%` : `${diffPct}%`})
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', fontSize: '0.85rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', padding: '0.5rem 0', borderBottom: '1px solid var(--border)' }}>
              <span style={{ color: 'var(--text-muted)' }}>Target District:</span>
              <span style={{ fontWeight: 600 }}>{district}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', padding: '0.5rem 0', borderBottom: '1px solid var(--border)' }}>
              <span style={{ color: 'var(--text-muted)' }}>Required Oral Cholera Vaccine (OCV) Doses:</span>
              <span style={{ fontWeight: 600 }}>{(simulatedCases * 12).toLocaleString()} doses recommended</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', padding: '0.5rem 0' }}>
              <span style={{ color: 'var(--text-muted)' }}>Water Purification Tablets (Halazone):</span>
              <span style={{ fontWeight: 600 }}>{(simulatedCases * 180).toLocaleString()} units</span>
            </div>
          </div>

          <div style={{ marginTop: '1.25rem', padding: '0.75rem', background: '#eaf4fd', border: '1px solid #cfe5f8', borderRadius: '6px', fontSize: '0.8rem', color: 'var(--primary)', display: 'flex', gap: '0.5rem' }}>
            <AlertCircle size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
            <span>Illustrative only: these figures come from a simple formula, not a trained model.</span>
          </div>
        </div>
      </div>
    </div>
  );
}
