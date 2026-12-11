import DemoBanner from '../components/DemoBanner';
import React from 'react';
import { Landmark, CheckCircle, AlertTriangle, ShieldCheck } from 'lucide-react';

export default function InvestmentOverlay() {
  const wbProjects = [
    {
      id: 'P172826',
      name: 'Resilient Infrastructure for Sub-project Vulnerability Reduction (RIVER)',
      commitment: '$500 Million USD',
      approved: '2022',
      status: 'Active',
      districts: ['Sunamganj', 'Habiganj', 'Netrokona', 'Kishoreganj', 'Kurigram', 'Gaibandha', 'Bogura'],
      interventions: '500+ multipurpose flood shelters with raised solar-powered potable water purification & dedicated AWD isolation rooms.',
      alignmentScore: '94% High Need Match'
    },
    {
      id: 'P181042',
      name: 'Emergency 2024-2025 Flood Recovery and Resilience Financing',
      commitment: '$270 Million USD',
      approved: '2025',
      status: 'Under Implementation',
      districts: ['Feni', 'Noakhali', 'Cumilla', 'Sylhet', 'Moulvibazar'],
      interventions: 'Reconstruction of 79 multipurpose shelters, embankment breach stabilization, tube well chlorination kits.',
      alignmentScore: '89% High Need Match'
    },
    {
      id: 'P170881',
      name: 'Bangladesh Rural Water, Sanitation and Hygiene (WASH) for Human Capital',
      commitment: '$200 Million USD',
      approved: '2020',
      status: 'Active',
      districts: ['Mymensingh', 'Rangpur', 'Rajshahi', 'Barishal'],
      interventions: 'Community-piped water schemes, elimination of open defecation, secondary school menstrual & hygiene facilities.',
      alignmentScore: '82% Moderate Need Match'
    }
  ];

  return (
    <div>
      <DemoBanner>World Bank project data returned no matching projects, so this page shows placeholder content.</DemoBanner>
      <div style={{ marginBottom: '1.5rem' }}>
        <h2>World Bank Infrastructure & Risk Overlay (RQ4)</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
          Spatial intersection of predicted high-risk cholera clusters with ongoing and planned World Bank disaster & WASH investments
        </p>
      </div>

      <div className="grid-kpi">
        <div className="card">
          <div className="kpi-title">Tracked WB Financing</div>
          <div className="kpi-value">$970M</div>
          <div className="kpi-sub">Total active flood & WASH operations</div>
        </div>
        <div className="card">
          <div className="kpi-title">Priority District Coverage</div>
          <div className="kpi-value">16 / 19</div>
          <div className="kpi-sub">Top vulnerable districts covered by active projects</div>
        </div>
        <div className="card">
          <div className="kpi-title">Shelter WASH Protection</div>
          <div className="kpi-value">579 Units</div>
          <div className="kpi-sub">Solar-pumped potable water points</div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginBottom: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Landmark size={20} color="var(--primary)" /> Active Multilateral Operations & Spatial Need Conformance
        </h3>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          {wbProjects.map((p) => (
            <div key={p.id} style={{ background: 'var(--bg-soft)', padding: '1.25rem', borderRadius: '8px', borderLeft: '4px solid #0284c7' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: '1.05rem' }}>{p.name}</div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Project ID: {p.id} • Approved: {p.approved} • Status: {p.status}</div>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div style={{ fontWeight: 800, fontSize: '1.15rem', color: 'var(--text-main)' }}>{p.commitment}</div>
                  <span className="badge badge-success" style={{ marginTop: '0.25rem' }}>{p.alignmentScore}</span>
                </div>
              </div>

              <div style={{ margin: '0.75rem 0', fontSize: '0.875rem' }}>
                <span style={{ color: 'var(--text-muted)' }}>Target High-Risk Districts: </span>
                <span style={{ fontWeight: 500 }}>{p.districts.join(', ')}</span>
              </div>

              <div style={{ fontSize: '0.825rem', color: 'var(--text-muted)', background: 'var(--bg-soft)', padding: '0.75rem', borderRadius: '6px' }}>
                <strong style={{ color: 'var(--text-main)' }}>Key Interventions: </strong>{p.interventions}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
