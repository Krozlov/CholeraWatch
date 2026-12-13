import React, { useEffect, useMemo, useState } from 'react';
import { fetchDistrictAnnual, fetchBoundaries } from '../api/client';
import { MapPin, Info, Users, Droplets, Thermometer } from 'lucide-react';

// Risk colours keyed to the API's relative bands (median / 90th percentile of the year).
const RISK_COLOR = {
  very_high: 'var(--danger)',
  high: 'var(--warning)',
  moderate: 'var(--info)',
};
const RISK_LABEL = { very_high: 'Very high', high: 'High', moderate: 'Moderate' };

function rings(geometry) {
  // Supports Polygon and MultiPolygon. Returns the outer ring of each polygon.
  if (!geometry) return [];
  if (geometry.type === 'Polygon') return [geometry.coordinates[0]];
  if (geometry.type === 'MultiPolygon') return geometry.coordinates.map((p) => p[0]);
  return [];
}

function project(features) {
  // Fit an equirectangular projection of every vertex into a fixed viewBox.
  const pts = [];
  for (const f of features) for (const ring of rings(f.geometry)) for (const p of ring) pts.push(p);
  if (!pts.length) return { pathFor: () => '', box: { w: 600, h: 400 } };
  // Bounds by loop: a GeoJSON file has far too many vertices for Math.min(...points).
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const [x, y] of pts) {
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (y < minY) minY = y;
    if (y > maxY) maxY = y;
  }
  const W = 600, pad = 8;
  const scale = (W - pad * 2) / (maxX - minX);
  const H = (maxY - minY) * scale + pad * 2;
  const toXY = ([x, y]) => [pad + (x - minX) * scale, pad + (maxY - y) * scale];
  const pathFor = (geometry) =>
    rings(geometry)
      .map((ring) => 'M' + ring.map((p) => toXY(p).map((v) => v.toFixed(1)).join(',')).join('L') + 'Z')
      .join(' ');
  return { pathFor, box: { w: W, h: H } };
}

export default function RiskMap() {
  const [data, setData] = useState(null);
  const [geo, setGeo] = useState(null);
  const [error, setError] = useState(null);
  const [year, setYear] = useState(null);
  const [metric, setMetric] = useState('cases'); // 'cases' | 'rate'
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    Promise.all([fetchDistrictAnnual(), fetchBoundaries()]).then(([d, g]) => {
      if (d?.error) setError(d.error);
      else { setData(d); setYear(d.year); }
      if (g && g.type === 'FeatureCollection') setGeo(g);
    });
  }, []);

  useEffect(() => {
    if (year == null) return;
    fetchDistrictAnnual(year).then((d) => { if (d && !d.error) setData(d); });
  }, [year]);

  const byName = useMemo(() => {
    const m = {};
    for (const r of data?.districts || []) for (const n of r.names || [r.district]) m[n] = r;
    return m;
  }, [data]);

  const lookup = (props) => {
    const raw = props.adm2_name || props.district || props.name || '';
    return byName[String(raw).toLowerCase()] || null;
  };

  const shapes = useMemo(() => {
    if (!geo) return null;
    const { pathFor, box } = project(geo.features);
    return { pathFor, box, features: geo.features };
  }, [geo]);

  const valueOf = (r) => (!r ? null : metric === 'rate' ? r.rate_per_100k : r.cases);
  const selectedRec = selected ? byName[selected] : null;
  const fmt = (v) => (v == null ? '—' : Number(v).toLocaleString());

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <div>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', marginTop: 0 }}>
            {data
              ? `Confirmed annual waterborne-disease cases by district, ${data.year} (BBS-derived, 64 districts). Click a district for detail.`
              : 'Loading district data…'}
          </p>
        </div>
        {data && (
          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Year</span>
            {data.years_available.map((y) => (
              <button key={y} onClick={() => setYear(y)}
                style={{
                  background: year === y ? 'var(--primary)' : 'transparent',
                  border: year === y ? 'none' : '1px solid var(--border)',
                  color: year === y ? '#fff' : 'var(--text-muted)',
                  padding: '0.25rem 0.65rem', borderRadius: 6, fontSize: '0.85rem',
                }}>{y}</button>
            ))}
            <span style={{ width: 1, height: 20, background: 'var(--border)', margin: '0 0.25rem' }} />
            {['cases', 'rate'].map((m) => (
              <button key={m} onClick={() => setMetric(m)}
                style={{
                  background: metric === m ? 'var(--primary)' : 'transparent',
                  border: metric === m ? 'none' : '1px solid var(--border)',
                  color: metric === m ? '#fff' : 'var(--text-muted)',
                  padding: '0.25rem 0.65rem', borderRadius: 6, fontSize: '0.85rem',
                }}>{m === 'cases' ? 'Total cases' : 'Per 100k'}</button>
            ))}
          </div>
        )}
      </div>

      {error && (
        <div className="notice" style={{ marginBottom: '1rem' }}>
          <b>District data unavailable.</b> {error}
        </div>
      )}

      {data && (
        <div className="grid-kpi" style={{ marginBottom: '1.25rem' }}>
          <div className="card"><div className="kpi-sub">Year</div><div className="kpi-value">{data.year}</div></div>
          <div className="card"><div className="kpi-sub">Total cases (64 districts)</div><div className="kpi-value">{fmt(data.total_cases)}</div></div>
          <div className="card"><div className="kpi-sub">Mean rate / 100k</div><div className="kpi-value">{data.mean_rate_per_100k ?? '—'}</div></div>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '1.5rem' }}>
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap', gap: '0.5rem' }}>
            <h3 style={{ fontSize: '1rem' }}>{metric === 'rate' ? 'Rate per 100,000' : 'Confirmed cases'}</h3>
            <div style={{ display: 'flex', gap: '0.9rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              {Object.entries(RISK_LABEL).map(([k, label]) => (
                <span key={k} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                  <span style={{ width: 10, height: 10, background: RISK_COLOR[k], borderRadius: 2 }} /> {label}
                </span>
              ))}
            </div>
          </div>

          {shapes ? (
            <div style={{ background: 'var(--bg-soft)', borderRadius: 8, padding: '0.5rem' }}>
              <svg viewBox={`0 0 ${shapes.box.w} ${shapes.box.h}`} style={{ width: '100%', height: 'auto', display: 'block' }} role="img"
                   aria-label={`Choropleth of ${metric === 'rate' ? 'rate per 100k' : 'confirmed cases'} by district`}>
                {shapes.features.map((f, i) => {
                  const rec = lookup(f.properties);
                  const active = rec && rec.district === selected;
                  const fill = rec ? (RISK_COLOR[rec.risk] || 'var(--border)') : 'var(--border)';
                  const name = f.properties.adm2_name || `District ${i}`;
                  return (
                    <path key={i} d={shapes.pathFor(f.geometry)} fill={fill}
                      fillOpacity={active ? 1 : 0.82}
                      stroke={active ? '#fff' : 'var(--bg-soft)'}
                      strokeWidth={active ? 1.6 : 0.6}
                      style={{ cursor: rec ? 'pointer' : 'default' }}
                      onClick={() => rec && setSelected(rec.district)}>
                      <title>{`${name}: ${rec ? fmt(valueOf(rec)) + (metric === 'rate' ? ' /100k' : ' cases') : 'no data'}`}</title>
                    </path>
                  );
                })}
              </svg>
            </div>
          ) : (
            <div style={{ color: 'var(--text-muted)', padding: '2rem 0' }}>Boundary file not available.</div>
          )}

          <div style={{ marginTop: '0.75rem', fontSize: '0.78rem', color: 'var(--text-muted)', display: 'flex', gap: '0.4rem', alignItems: 'flex-start' }}>
            <Info size={14} style={{ marginTop: 2, flexShrink: 0 }} />
            {data?.note}
          </div>
        </div>

        <div className="card">
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <MapPin size={18} color="var(--primary)" /> District profile
          </h3>
          {selectedRec ? (
            <div>
              <div style={{ background: 'var(--bg-soft)', padding: '1rem', borderRadius: 8, marginBottom: '1rem' }}>
                <div style={{ fontSize: '1.2rem', fontWeight: 700, textTransform: 'capitalize' }}>{selectedRec.district}</div>
                <div style={{ marginTop: '0.6rem', display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <span className="badge" style={{ background: RISK_COLOR[selectedRec.risk], color: '#fff' }}>{RISK_LABEL[selectedRec.risk]}</span>
                  <span className="badge badge-info">{data.year}</span>
                </div>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Confirmed cases</div>
                  <div style={{ fontSize: '1.3rem', fontWeight: 700 }}>{fmt(selectedRec.cases)}</div>
                </div>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', gap: 4, alignItems: 'center' }}><Users size={13} /> Rate per 100k</div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 600 }}>{selectedRec.rate_per_100k ?? '—'}</div>
                </div>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', gap: 4, alignItems: 'center' }}><Users size={13} /> Population</div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 600 }}>{fmt(selectedRec.population)}</div>
                </div>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', gap: 4, alignItems: 'center' }}><Droplets size={13} /> Annual rainfall</div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 600 }}>{selectedRec.rainfall_mm_annual != null ? `${fmt(selectedRec.rainfall_mm_annual)} mm` : '—'}</div>
                </div>
                <div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', gap: 4, alignItems: 'center' }}><Thermometer size={13} /> Mean temperature</div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 600 }}>{selectedRec.temp_c_mean != null ? `${selectedRec.temp_c_mean} °C` : '—'}</div>
                </div>
              </div>
            </div>
          ) : (
            <div style={{ color: 'var(--text-muted)' }}>Click a district on the map to see its cases, population and climate.</div>
          )}
        </div>
      </div>
    </div>
  );
}
