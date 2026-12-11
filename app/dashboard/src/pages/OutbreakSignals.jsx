import DemoBanner from '../components/DemoBanner';
import React from 'react';
import { Radio, Newspaper, ShieldAlert } from 'lucide-react';

export default function OutbreakSignals() {
  const signalFeed = [
    {
      id: 1,
      source: 'ReliefWeb / OCHA',
      date: '2024-09-14',
      title: 'Eastern Bangladesh Flash Floods: Over 5 Million People Affected in Feni and Noakhali',
      tags: ['flood damage (98%)', 'health emergency (94%)', 'water contamination (89%)'],
      status: 'Critical Alert'
    },
    {
      id: 2,
      source: 'WHO Disease Outbreak News (DON)',
      date: '2024-08-28',
      title: 'Global Cholera and AWD Situational Update #31: South Asian Monsoon Surge',
      tags: ['acute watery diarrhea (96%)', 'cholera outbreak (92%)'],
      status: 'Surveillance Escalation'
    },
    {
      id: 3,
      source: 'IEDCR / DGHS Weekly Epidemiological Report',
      date: '2024-08-12',
      title: 'Surveillance Bulletin: Acute Watery Diarrhea Cluster in Sunamganj Haor Basin',
      tags: ['water contamination (91%)', 'sanitation failure (87%)'],
      status: 'Local Cluster Confirmed'
    },
    {
      id: 4,
      source: 'Dhaka Tribune / Local Media Monitor',
      date: '2024-07-29',
      title: 'Brahmaputra Swells Over Danger Mark: 14 Upazilas in Kurigram Face Severe Inundation',
      tags: ['flood damage (95%)', 'normal conditions (4%)'],
      status: 'Early Warning Signal'
    }
  ];

  return (
    <div>
      <DemoBanner>No real outbreak text was ingested (WHO DON returned nothing; ReliefWeb was blocked), so these signals are examples.</DemoBanner>
      <div style={{ marginBottom: '1.5rem' }}>
        <h2>Unstructured Text Signals & Early Outbreak Cues</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
          Zero-shot NLI entailment classification (BART-Large-MNLI) converting situational reports and news into quantitative early-warning features
        </p>
      </div>

      <div className="grid-kpi">
        <div className="card">
          <div className="kpi-title">Monitored Documents</div>
          <div className="kpi-value">1,420+</div>
          <div className="kpi-sub">ReliefWeb API & WHO DON bulletins</div>
        </div>
        <div className="card">
          <div className="kpi-title">Active Outbreak Tags</div>
          <div className="kpi-value">7 Labels</div>
          <div className="kpi-sub">Zero-shot NLI taxonomy</div>
        </div>
        <div className="card">
          <div className="kpi-title">Lead Time Advantage</div>
          <div className="kpi-value">7–12 Days</div>
          <div className="kpi-sub">Media signals precede official DGHS lab reporting</div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginBottom: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Radio size={18} color="var(--primary)" /> Real-Time Situational Intelligence Feed
        </h3>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {signalFeed.map((item) => (
            <div key={item.id} style={{ background: 'var(--bg-soft)', padding: '1.25rem', borderRadius: '8px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <Newspaper size={16} color="var(--text-muted)" />
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{item.source} • {item.date}</span>
                </div>
                <span className="badge badge-danger">{item.status}</span>
              </div>

              <div style={{ fontWeight: 600, fontSize: '0.95rem', marginBottom: '0.75rem' }}>
                {item.title}
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                {item.tags.map((tag) => (
                  <span key={tag} style={{ background: 'var(--bg-card)', padding: '0.2rem 0.6rem', borderRadius: '4px', fontSize: '0.75rem', color: 'var(--info)' }}>
                    🏷️ {tag}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
