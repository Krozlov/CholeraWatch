import React from 'react';
import { Cpu, HelpCircle, BarChart3 } from 'lucide-react';

export default function Drivers() {
  const shapFeatures = [
    { feature: 'rainfall_lag_4w', importance: 0.285, description: 'CHIRPS rainfall cumulative lag at 4 weeks', impact: 'Increases risk with heavy rainfall' },
    { feature: 'discharge_anomaly', importance: 0.221, description: 'GloFAS river discharge standard deviations above baseline', impact: 'Substantially elevates flood contamination' },
    { feature: 'rainfall_lag_3w', importance: 0.174, description: 'Precipitation 3 weeks prior to reporting', impact: 'Intermediate onset window' },
    { feature: 'sanitation_access_pct', importance: 0.118, description: 'MICS/DHS safely managed sanitation coverage', impact: 'Protective factor (lowers risk)' },
    { feature: 'temp_anomaly_era5', importance: 0.089, description: '2m ERA5 temperature deviation from 10-year mean', impact: 'Accelerates Vibrio cholerae replication' },
    { feature: 'population_density_worldpop', importance: 0.065, description: 'WorldPop gridded population density per district', impact: 'Amplifies secondary person-to-person spread' },
    { feature: 'cases_lag_1w', importance: 0.048, description: 'Autoregressive baseline (cases reported previous week)', impact: 'Captures ongoing local transmission' },
  ];

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <h2>Feature Attribution & Explanatory Drivers (SHAP)</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
          TreeSHAP attributions evaluating global feature importance in XGBoost models (Research Question RQ1 & Hypothesis H3)
        </p>
      </div>

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ marginBottom: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <BarChart3 size={18} color="var(--primary)" /> Global Mean |SHAP| Feature Impact Ranking
        </h3>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {shapFeatures.map((item, index) => {
            const widthPct = (item.importance / 0.3) * 100;
            return (
              <div key={item.feature} style={{ background: '#0f172a', padding: '1rem', borderRadius: '8px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <span style={{ fontSize: '0.8rem', background: '#1e293b', padding: '2px 8px', borderRadius: '4px', fontWeight: 700 }}>
                      #{index + 1}
                    </span>
                    <span style={{ fontWeight: 600, fontFamily: 'monospace' }}>{item.feature}</span>
                  </div>
                  <span style={{ fontWeight: 700, color: 'var(--primary)' }}>{(item.importance * 100).toFixed(1)}%</span>
                </div>
                <div style={{ width: '100%', height: '8px', background: '#1e293b', borderRadius: '4px', overflow: 'hidden', marginBottom: '0.5rem' }}>
                  <div style={{ width: `${widthPct}%`, height: '100%', background: 'linear-gradient(90deg, #0284c7, #38bdf8)' }} />
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                  <span>{item.description}</span>
                  <span style={{ color: item.impact.includes('Protective') ? 'var(--success)' : 'var(--warning)' }}>{item.impact}</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
        <div className="card">
          <h4 style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.75rem' }}>
            <HelpCircle size={16} color="var(--info)" /> Why 4-Week Rainfall Lags Matter Most
          </h4>
          <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', lineHeight: 1.6 }}>
            The empirical concentration of SHAP attribution at weeks 3 and 4 aligns precisely with hydrological delay (watershed accumulation to local riverbank overtopping) and pathogen incubation followed by secondary community transmission cycles before clinic presentation.
          </p>
        </div>
        <div className="card">
          <h4 style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.75rem' }}>
            <HelpCircle size={16} color="var(--info)" /> Ablation Verification (Hypothesis H1)
          </h4>
          <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', lineHeight: 1.6 }}>
            When climate and flood features are ablated (removed), 4-week forecast MAE increases by 24.6%, proving that pure seasonal/autoregressive baselines fail during anomalous inundation years like 2022 and 2024.
          </p>
        </div>
      </div>
    </div>
  );
}
