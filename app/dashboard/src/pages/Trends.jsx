import React, { useEffect, useState } from 'react';
import Notice from '../components/Notice';
import BarChart from '../components/BarChart';
import { fetchWeeklyHistory } from '../api/client';
import { CalendarDays, CloudRain, BarChart3 } from 'lucide-react';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const mean = (xs) => xs.reduce((a, b) => a + b, 0) / Math.max(xs.length, 1);

export default function Trends() {
  const [h, setH] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { fetchWeeklyHistory().then((r) => (r.error ? setError(r.error) : setH(r))); }, []);
  if (error) return <Notice kind="error">{error}</Notice>;
  if (!h) return <p className="muted">Loading real weekly data…</p>;

  const byMonth = MONTHS.map((label, i) => {
    const rows = h.weeks.filter((w) => Number(w.week.slice(5, 7)) === i + 1);
    return {
      label,
      cases: mean(rows.map((r) => r.cases)),
      rain: mean(rows.filter((r) => r.rain_mm != null).map((r) => r.rain_mm)),
    };
  });
  const lastYear = h.last_week.slice(0, 4);
  const years = [...new Set(h.weeks.map((w) => w.week.slice(0, 4)))].filter((yr) => yr !== lastYear);
  const annual = years.map((yr) => ({ label: `'${yr.slice(2)}`, year: yr, value: h.weeks.filter((w) => w.week.startsWith(yr)).reduce((s, w) => s + w.cases, 0) }));
  const early = mean(h.weeks.filter((w) => w.week < '2011').map((w) => w.cases));
  const late = mean(h.weeks.filter((w) => w.week >= '2011').map((w) => w.cases));
  const peakA = byMonth.slice(2, 6).reduce((a, b) => (b.cases > a.cases ? b : a));
  const peakB = byMonth.slice(7, 11).reduce((a, b) => (b.cases > a.cases ? b : a));
  const wettest = byMonth.reduce((a, b) => (b.rain > a.rain ? b : a));

  return (
    <div>
      <div style={{ marginBottom: '1.25rem' }}>
        <h2>Seasonality and long-term trend</h2>
        <p className="muted" style={{ fontSize: '0.9rem' }}>
          Real weekly confirmed cholera at icddr,b Dhaka Hospital, {h.first_week} to {h.last_week} ({h.n_weeks} weeks), with weekly rainfall at Dhaka.
        </p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem', marginBottom: '1.5rem' }}>
        <div className="card">
          <h3 style={{ marginBottom: '0.25rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <CalendarDays size={18} color="var(--primary)" /> Cases peak in {peakA.label} and again in {peakB.label}
          </h3>
          <p className="muted small" style={{ marginBottom: '0.75rem' }}>Mean confirmed cases per week, by calendar month</p>
          <BarChart data={byMonth.map((m) => ({ label: m.label, value: m.cases }))} unit=" cases"
            highlight={(d) => d.label === peakA.label || d.label === peakB.label} />
        </div>
        <div className="card">
          <h3 style={{ marginBottom: '0.25rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <CloudRain size={18} color="var(--info)" /> Rain peaks in {wettest.label}, between the two case peaks
          </h3>
          <p className="muted small" style={{ marginBottom: '0.75rem' }}>Mean weekly rainfall at Dhaka (mm), by calendar month</p>
          <BarChart data={byMonth.map((m) => ({ label: m.label, value: m.rain }))} unit=" mm" color="#06b6d4"
            highlight={(d) => d.label === wettest.label} />
        </div>
      </div>

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ marginBottom: '0.25rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <BarChart3 size={18} color="var(--primary)" /> Cases fell from {early.toFixed(1)} to {late.toFixed(1)} a week after 2010
        </h3>
        <p className="muted small" style={{ marginBottom: '0.75rem' }}>Confirmed cases per full year, {years[0]}-{years.at(-1)} (2020-2021 lowered by COVID-19 lockdowns)</p>
        <BarChart data={annual} unit=" cases" height={240} width={1100} highlight={(d) => d.year < '2011'} />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1.25rem' }}>
        <div className="card">
          <h4>Two peaks a year</h4>
          <p className="muted small" style={{ marginTop: '0.5rem' }}>
            The first peak comes before the monsoon, in the hot, dry months. The second follows the rains. The seasonal cycle is the strongest signal in the data.
          </p>
        </div>
        <div className="card">
          <h4>Unusual weather adds little</h4>
          <p className="muted small" style={{ marginTop: '0.5rem' }}>
            Once the normal season is accounted for, wetter and hotter weeks are followed by slightly more cases, but adding weather to the model does not improve forecasts or early warning (see the Evidence page).
          </p>
        </div>
        <div className="card">
          <h4>A level shift after 2010</h4>
          <p className="muted small" style={{ marginTop: '0.5rem' }}>
            Cases roughly halved after 2010. The cause is not identified in this data; forecasting models must adapt to the lower level.
          </p>
        </div>
      </div>
    </div>
  );
}
