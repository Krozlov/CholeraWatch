import React, { useEffect, useState } from 'react';
import { MapPin, CloudRain, Thermometer, Waves, Wind, Globe2, Info, ShieldCheck, BellRing } from 'lucide-react';
import { Link } from 'react-router-dom';
import { fetchLiveOutlook } from '../api/client';
import Notice from '../components/Notice';
import SkyScene from '../components/SkyScene';
import WeatherIcon, { LEVELS, LevelChip } from '../components/WeatherIcon';
import SeasonChart from '../components/SeasonChart';
import RainChart from '../components/RainChart';

// Prevention tips, from the WHO cholera fact sheet in the chatbot's sources.
const TIPS = [
  ['Water and food carry it', 'Cholera spreads through food or water contaminated with Vibrio cholerae.'],
  ['Treat your water', 'Purification tablets that leave at least 0.5 mg/L of free chlorine help make drinking water safe.'],
  ['Rehydrate fast', 'Severe watery diarrhoea can dehydrate a person within hours. Oral rehydration salts (ORS) and quick care save lives.'],
  ['Careful after floods', 'Floods can overflow latrines and sewers into shallow wells. Take extra care with water after flooding.'],
  ['Vaccines help', 'Two doses of oral cholera vaccine protect 65–85% of people for up to three years.'],
  ['Mind raw food', 'Raw seafood and crops watered with contaminated water can spread cholera.'],
];

function TipCard() {
  const [i, setI] = useState(() => new Date().getDate() % TIPS.length);
  const [title, text] = TIPS[i];
  return (
    <div className="card tip-card">
      <span className="tip-icon" aria-hidden="true"><ShieldCheck size={22} /></span>
      <div style={{ flex: 1 }}>
        <div className="kpi-title">Prevention tip</div>
        <div className="tip-title">{title}</div>
        <div className="muted small">{text}</div>
        <div className="tip-dots" role="tablist" aria-label="More tips">
          {TIPS.map(([t], k) => (
            <button key={t} type="button" className={k === i ? 'on' : ''} onClick={() => setI(k)}
              aria-label={`Tip ${k + 1}: ${t}`} aria-selected={k === i} role="tab" />
          ))}
        </div>
        <div className="muted" style={{ fontSize: '0.72rem', marginTop: '0.35rem' }}>Source: WHO cholera fact sheet</div>
      </div>
    </div>
  );
}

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
  const span = (data.basis.match(/(\d{4})\D(\d{4}) \(median/) || []).slice(1).join('-') || '2011-2023';
  const casesEnd = data.cases_end ? monthYear(data.cases_end) : 'July 2024';
  const mf = data.model_forecast;
  const mfNext = mf?.horizons?.[0];
  const mfAlarm = mf?.recommended_alarm ? mf.recommended_alarm.on : mfNext?.alarm;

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
            <div style={{ marginTop: '0.5rem' }}>Case data end in {casesEnd}, so this is the usual seasonal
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
            <Condition icon={CloudRain} tint={{ bg: 'var(--tint-rain-bg)', fg: 'var(--tint-rain)' }} title="Rainfall"
              value={`${climate.rainfall_mm} mm`}
              sub={climate.rainfall_pct_of_normal != null ? `${climate.rainfall_pct_of_normal}% of normal (${climate.rainfall_normal_mm} mm)` : null} />
            <Condition icon={Thermometer} tint={{ bg: 'var(--tint-heat-bg)', fg: 'var(--tint-heat)' }} title="Temperature"
              value={`${climate.temp_c} °C`}
              sub={<span className={climate.temp_anomaly_c > 0 ? 'up' : climate.temp_anomaly_c < 0 ? 'down' : ''}>
                {signed(climate.temp_anomaly_c, ' °C')} vs normal</span>} />
          </>
        ) : (
          <Condition off icon={CloudRain} tint={{ bg: 'var(--tint-off-bg)', fg: 'var(--tint-off)' }} title="Rainfall & temperature"
            value="Not updated yet" sub="Run the live update on the server" />
        )}
        {enso ? (
          <Condition icon={Globe2} tint={{ bg: 'var(--tint-globe-bg)', fg: 'var(--tint-globe)' }} title="El Niño (Pacific)"
            value={enso.state} sub={`Niño 3.4: ${signed(enso.value, ' °C')} · ${shortMonth(enso.month)}`} />
        ) : (
          <Condition off icon={Globe2} tint={{ bg: 'var(--tint-off-bg)', fg: 'var(--tint-off)' }} title="El Niño (Pacific)" value="Not updated yet" />
        )}
        {iod && (
          <Condition icon={Wind} tint={{ bg: 'var(--tint-wind-bg)', fg: 'var(--tint-wind)' }} title="Indian Ocean Dipole"
            value={iod.state} sub={`DMI: ${signed(iod.value, ' °C')} · ${shortMonth(iod.month)}`} />
        )}
        {rivers.length ? rivers.map(([name, r]) => (
          <Condition key={name} icon={Waves} tint={{ bg: 'var(--tint-river-bg)', fg: 'var(--tint-river)' }} title={name}
            value={`${r.discharge_m3s.toLocaleString('en-US')} m³/s`}
            sub={r.pct_of_normal != null ? `${r.pct_of_normal}% of normal · ${shortMonth(r.month)}` : shortMonth(r.month)} />
        )) : (
          <Condition off icon={Waves} tint={{ bg: 'var(--tint-off-bg)', fg: 'var(--tint-off)' }} title="River flow"
            value="Not updated yet" sub="Run the live update on the server" />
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
            Typical cases each month, {span}. Two peaks: before the monsoon (April-May) and after it (October).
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

      {mfNext && (
        <div className="card" style={{ marginTop: '1.5rem', display: 'flex', gap: '1rem', alignItems: 'flex-start' }}>
          <span className="cond-icon" style={{ background: mfAlarm ? 'var(--tint-heat-bg)' : 'var(--tint-river-bg)' }}>
            <BellRing size={18} color={mfAlarm ? 'var(--danger)' : 'var(--success)'} />
          </span>
          <div style={{ flex: 1 }}>
            <div className="kpi-title">Weekly model · last forecast</div>
            <div style={{ fontWeight: 600, margin: '0.2rem 0' }}>
              Week of {mfNext.week}: about {mfNext.expected_cases.toFixed(1)} cases (80% interval {mfNext.interval80[0]}-{mfNext.interval80[1]}), alarm {mfAlarm ? 'ON' : 'off'}
            </div>
            <div className="muted small">
              This is the week right after the case data end ({mf.last_observed_week}), not this week. It shows what the early warning
              system would say once new weekly counts arrive. <Link to="/research">See the model</Link>.
            </div>
          </div>
        </div>
      )}

      <div style={{ marginTop: '1rem' }}><TipCard /></div>

      <p className="muted small" style={{ marginTop: '1.25rem' }}>{data.basis}</p>
    </div>
  );
}
