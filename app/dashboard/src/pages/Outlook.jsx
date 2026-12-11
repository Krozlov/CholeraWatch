import React, { useEffect, useState } from 'react';
import { MapPin, CloudRain, Thermometer, Waves, Wind, Globe2, Info } from 'lucide-react';
import { fetchLiveOutlook } from '../api/client';
import Notice from '../components/Notice';
import SkyScene from '../components/SkyScene';
import WeatherIcon, { LEVELS, LevelChip } from '../components/WeatherIcon';
import SeasonChart from '../components/SeasonChart';
import RainChart from '../components/RainChart';

const monthYear = (ym) => new Date(`${ym}-01T00:00:00Z`).toLocaleString('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' });
const shortMonth = (ym) => new Date(`${ym}-01T00:00:00Z`).toLocaleString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' });
const signed = (v, unit) => `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v)}${unit}`;

function Condition({ icon: Icon, tint, title, value, sub, off }) {
  return (
    <div className={`card ${off ? 'cond-off' : ''}`}>
      <div className="cond-head">
        <span className="cond-icon" style={{ background: tint.bg }}><Icon size={18} color={tint.fg} /></span>
        {title}
      </div>
      <div className="cond-value">{value}</div>
      {sub && <div className="cond-sub">{sub}</div>}
    </div>
  );
}

export default function Outlook() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchLiveOutlook(3).then((d) => (d.error ? setError(d.error) : setData(d)));
  }, []);

  if (error) return <div className="page"><Notice kind="error">{error}</Notice></div>;
  if (!data) return <div className="page"><p className="muted">Loading the outlook…</p></div>;

  const first = data.outlook[0];
  const L = LEVELS[first.level];
  const c = data.conditions || {};
  const climate = c.climate, enso = c.indices?.nino34_anom, iod = c.indices?.dmi;
  const rivers = c.river ? Object.entries(c.river) : [];

  return (
    <div className="page">
      <section className={`hero hero-${first.level}`} aria-labelledby="hero-month">
        <SkyScene level={first.level} />
        <div className="hero-grid">
          <div>
            <div className="hero-place"><MapPin size={15} /> {data.location}</div>
            <div className="hero-month" id="hero-month">Cholera outlook · {monthYear(first.month)}</div>
            <div className="hero-main">
              <WeatherIcon level={first.level} size={72} />
              <div className="hero-cases">~{first.typical_cases}<small>cases</small></div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
              <LevelChip level={first.level} />
              <span className="hero-line">
                {first.month_name} is usually {L.word}: {first.range_low}–{first.range_high} cases in most years.
              </span>
            </div>
          </div>
          <div className="hero-side">
            <b>What this means.</b> The typical number of confirmed cholera cases this month at icddr,b
            Dhaka Hospital, like a weather normal. It ranks <b>#{first.rank_in_year} of 12</b> months in the
            cholera year.
            <div style={{ marginTop: '0.5rem' }}>Case data end in December 2021, so this is the usual seasonal
            pattern, not a count of this year's cases.</div>
          </div>
        </div>
      </section>

      <h2 className="section-title">Next months <small>seasonal outlook</small></h2>
      <div className="days">
        {data.outlook.map((m) => (
          <div className="card day" key={m.month}>
            <div className="day-name">{m.month_name}</div>
            <div className="day-year">{m.month.slice(0, 4)}</div>
            <div className="day-icon"><WeatherIcon level={m.level} size={44} /></div>
            <div className="day-cases">~{m.typical_cases}</div>
            <div className="day-range">usually {m.range_low}–{m.range_high} cases</div>
            <LevelChip level={m.level} />
          </div>
        ))}
      </div>

      <h2 className="section-title">
        Conditions now <small>{climate ? `Dhaka, ${shortMonth(climate.month)}` : 'live data'}</small>
      </h2>
      <div className="conds">
        {climate ? (
          <>
            <Condition icon={CloudRain} tint={{ bg: '#e3f0fc', fg: '#2f7fc6' }} title="Rainfall"
              value={`${climate.rainfall_mm} mm`}
              sub={climate.rainfall_pct_of_normal != null ? `${climate.rainfall_pct_of_normal}% of normal (${climate.rainfall_normal_mm} mm)` : null} />
            <Condition icon={Thermometer} tint={{ bg: '#fde9d8', fg: '#d0651a' }} title="Temperature"
              value={`${climate.temp_c} °C`}
              sub={<span className={climate.temp_anomaly_c > 0 ? 'up' : climate.temp_anomaly_c < 0 ? 'down' : ''}>
                {signed(climate.temp_anomaly_c, ' °C')} vs normal</span>} />
          </>
        ) : (
          <Condition off icon={CloudRain} tint={{ bg: '#eef2f6', fg: '#8a9bb0' }} title="Rainfall & temperature"
            value="Not updated yet" sub="Run the live update on the server" />
        )}
        {enso ? (
          <Condition icon={Globe2} tint={{ bg: '#e6f5ee', fg: '#2f9e6b' }} title="El Niño (Pacific)"
            value={enso.state} sub={`Niño 3.4: ${signed(enso.value, ' °C')} · ${shortMonth(enso.month)}`} />
        ) : (
          <Condition off icon={Globe2} tint={{ bg: '#eef2f6', fg: '#8a9bb0' }} title="El Niño (Pacific)" value="Not updated yet" />
        )}
        {iod && (
          <Condition icon={Wind} tint={{ bg: '#efeafd', fg: '#6b5bc9' }} title="Indian Ocean Dipole"
            value={iod.state} sub={`DMI: ${signed(iod.value, ' °C')} · ${shortMonth(iod.month)}`} />
        )}
        {rivers.length ? rivers.map(([name, r]) => (
          <Condition key={name} icon={Waves} tint={{ bg: '#e0f3f7', fg: '#1f8aa3' }} title={name}
            value={`${r.discharge_m3s.toLocaleString('en-US')} m³/s`}
            sub={r.pct_of_normal != null ? `${r.pct_of_normal}% of normal · ${shortMonth(r.month)}` : shortMonth(r.month)} />
        )) : (
          <Condition off icon={Waves} tint={{ bg: '#eef2f6', fg: '#8a9bb0' }} title="River flow"
            value="Not connected yet" sub="Needs a free Copernicus key (GloFAS)" />
        )}
      </div>
      <p className="muted small" style={{ marginTop: '0.6rem', display: 'flex', gap: '0.4rem', alignItems: 'flex-start' }}>
        <Info size={14} style={{ marginTop: 3, flexShrink: 0 }} /> {data.conditions_note}
        {data.live_meta?.updated_utc && ` Last updated ${data.live_meta.updated_utc.replace('T', ' ').replace('Z', ' UTC')}.`}
      </p>

      <div className="two-col" style={{ marginTop: '1.5rem' }}>
        <div className="card">
          <h3>The cholera year</h3>
          <p className="muted small" style={{ marginBottom: '0.5rem' }}>
            Typical cases each month, 2011–2021. Two peaks: before the monsoon (April–May) and after it (October).
            Outlined: the months ahead.
          </p>
          <SeasonChart cycle={data.seasonal_cycle} highlight={data.outlook.map((m) => Number(m.month.slice(5)))} />
          <div className="legend">
            {Object.entries(LEVELS).map(([k, v]) => <span key={k}><LevelChip level={k} /></span>)}
          </div>
        </div>
        <div className="card">
          <h3>Rainfall this year</h3>
          <p className="muted small" style={{ marginBottom: '0.5rem' }}>Last 12 complete months at Dhaka.</p>
          {climate?.last_12_months?.length ? <RainChart months={climate.last_12_months} />
            : <p className="muted small">Live rainfall appears here after the first update.</p>}
        </div>
      </div>

      <p className="muted small" style={{ marginTop: '1.25rem' }}>{data.basis}</p>
    </div>
  );
}
