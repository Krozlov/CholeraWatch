import React, { useEffect, useMemo, useState } from 'react';
import { fetchWorldBankProjects, fetchDistrictAnnual } from '../api/client';
import { Landmark, Search, ExternalLink } from 'lucide-react';

const FOCUS_KEYWORDS = ['flood', 'river', 'resilien', 'water', 'sanitation', 'wash', 'climate'];

function usd(v) {
  const n = Number(String(v ?? '').replace(/[^0-9.]/g, ''));
  if (!n) return '—';
  if (n >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6) return `$${(n / 1e6).toFixed(0)}M`;
  return `$${n.toLocaleString()}`;
}

export default function InvestmentOverlay() {
  const [projects, setProjects] = useState([]);
  const [districtData, setDistrictData] = useState(null);
  const [years, setYears] = useState(null);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState('');
  const [onlyFocus, setOnlyFocus] = useState(true);

  useEffect(() => {
    Promise.all([fetchWorldBankProjects(), fetchDistrictAnnual()]).then(([wb, dd]) => {
      if (wb?.error) setError(wb.error);
      else setProjects(wb.projects || []);
      if (dd && !dd.error) { setDistrictData(dd); setYears(dd.years_available); }
    });
  }, []);

  // Top-rate districts (per 100k) from the most recent year, used to rank alignment.
  const topRate = useMemo(() => {
    const rows = (districtData?.districts || [])
      .filter((d) => d.rate_per_100k != null)
      .sort((a, b) => b.rate_per_100k - a.rate_per_100k);
    return rows.slice(0, 20);
  }, [districtData]);
  const topNames = useMemo(() => new Set(topRate.map((d) => d.district)), [topRate]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return projects.filter((p) => {
      const name = (p.name || '').toLowerCase();
      if (onlyFocus && !FOCUS_KEYWORDS.some((k) => name.includes(k))) return false;
      if (q && !name.includes(q)) return false;
      return true;
    });
  }, [projects, query, onlyFocus]);

  // Heuristic: does the project's name touch a district that ranks in the top-20 cholera rate?
  const touchesHighBurden = (p) => {
    const name = (p.name || '').toLowerCase();
    // District names rarely appear in project titles; where they/themes do, mark it.
    return topRate.some((d) => name.includes(d.district));
  };

  const totals = useMemo(() => {
    const sum = filtered.reduce((acc, p) => acc + (Number(String(p.total_cost_usd ?? '').replace(/[^0-9.]/g, '')) || 0), 0);
    return { count: filtered.length, sum };
  }, [filtered]);

  return (
    <div>
      <div style={{ marginBottom: '1.25rem' }}>
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', marginTop: 0 }}>
          Bangladesh operations from the World Bank Projects API, alongside the districts with the highest
          confirmed cholera rate. {projects.length ? `${projects.length} projects loaded.` : ''}
        </p>
      </div>

      {error && (
        <div className="notice" style={{ marginBottom: '1rem' }}>
          <b>World Bank data unavailable.</b> {error}
        </div>
      )}

      <div className="grid-kpi" style={{ marginBottom: '1.25rem' }}>
        <div className="card"><div className="kpi-title">Projects shown</div><div className="kpi-value">{totals.count}</div></div>
        <div className="card"><div className="kpi-title">Total commitment</div><div className="kpi-value">{usd(totals.sum)}</div></div>
        <div className="card"><div className="kpi-title">High-burden districts (top 20 by rate)</div><div className="kpi-value">{topRate.length}</div><div className="kpi-sub">{districtData ? `based on ${districtData.year} counts` : ''}</div></div>
      </div>

      <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, background: 'var(--bg-soft)', border: '1px solid var(--border)', borderRadius: 8, padding: '0.4rem 0.6rem', flex: '1 1 260px' }}>
          <Search size={15} color="var(--text-muted)" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search project names (flood, water, river…)"
            style={{ border: 'none', background: 'transparent', color: 'var(--text-main)', outline: 'none', width: '100%', fontSize: '0.9rem' }} />
        </div>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.85rem', color: 'var(--text-muted)' }}>
          <input type="checkbox" checked={onlyFocus} onChange={(e) => setOnlyFocus(e.target.checked)} />
          Flood / water / resilience only
        </label>
      </div>

      <div className="card">
        <h3 style={{ marginBottom: '1.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Landmark size={20} color="var(--primary)" /> Operations
        </h3>
        {filtered.length === 0 ? (
          <div style={{ color: 'var(--text-muted)' }}>No projects match the current filter.</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
            {filtered.map((p) => (
              <div key={p.project_id} style={{ background: 'var(--bg-soft)', padding: '1rem 1.25rem', borderRadius: 8, borderLeft: '4px solid #0284c7' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap' }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: '1rem' }}>{p.name}</div>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: 2 }}>
                      {p.project_id} • {p.status || 'Status n/a'} • Approved {(p.approval_date || '').slice(0, 10) || 'n/a'}
                    </div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontWeight: 800, fontSize: '1.1rem' }}>{usd(p.total_cost_usd)}</div>
                    {touchesHighBurden(p) && (
                      <span className="badge badge-success" style={{ marginTop: 4, display: 'inline-block' }}>Mentions high-burden district</span>
                    )}
                  </div>
                </div>
                {p.url && (
                  <a href={p.url} target="_blank" rel="noreferrer" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: '0.8rem', marginTop: 8, color: 'var(--primary)' }}>
                    <ExternalLink size={13} /> World Bank project page
                  </a>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <div style={{ marginTop: '1rem', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
        Source: World Bank Projects &amp; Operations API, Bangladesh (data/raw/worldbank_projects_bgd.json).
        The overlay ranks districts by confirmed cholera rate; project-to-district linkage is by name only,
        because the API does not publish district coverage.
      </div>
    </div>
  );
}
