import React, { useEffect, useState } from 'react';
import StatCard from '../components/StatCard';
import Notice from '../components/Notice';
import WeeklyForecastChart from '../components/WeeklyForecastChart';
import { fetchWeeklyHistory, fetchWeeklyForecast } from '../api/client';
import { TrendingUp, Info, BellRing } from 'lucide-react';

const day = (d) => new Date(`${d}T00:00:00Z`).toLocaleString('en-US', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
const pct = (v) => `${Math.round(100 * v)}%`;

export default function Overview() {
  const [history, setHistory] = useState(null);
  const [fc, setFc] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all([fetchWeeklyHistory(), fetchWeeklyForecast()]).then(([h, f]) => {
      if (h.error || f.error) { setError(h.error || f.error); return; }
      setHistory(h); setFc(f);
    });
  }, []);

  if (error) return <Notice kind="error">{error}</Notice>;
  if (!history || !fc) return <p className="muted">Loading the weekly model…</p>;

  const next = fc.horizons[0];
  const rec = fc.recommended_alarm;
  const last = history.weeks.at(-1);
  const bt = history.backtest;
  const gain = ((1 - bt.mae / bt.mae_seasonal_naive) * 100).toFixed(0);
  const alarmOn = rec ? rec.on : next.alarm;

  return (
    <div>
      <Notice>
        Real data: weekly culture-confirmed cholera at icddr,b Dhaka Hospital, {day(history.first_week)} to {day(history.last_week)} (Monir et al., 2026).
        The forecast starts after the latest published week; with new weekly counts from icddr,b the same model forecasts the coming weeks.
      </Notice>

      <div className="grid-kpi">
        <StatCard
          title={`Forecast · week of ${day(next.week)}`}
          value={`${next.expected_cases.toFixed(1)} cases`}
          subtext={`80% interval ${next.interval80[0]}-${next.interval80[1]} · outbreak line ${next.outbreak_line}`}
          badge={alarmOn ? 'ALARM' : 'No alarm'}
          badgeType={alarmOn ? 'danger' : 'success'}
        />
        <StatCard
          title={`Last observed · week of ${day(last.week)}`}
          value={`${last.cases} cases`}
          subtext={`Same week a year earlier: ${history.weeks.at(-53).cases}`}
          badge="Observed"
          badgeType="info"
        />
        <StatCard
          title="Hold-out accuracy, 1 week ahead"
          value={`±${bt.mae.toFixed(1)}`}
          subtext={`Mean error, cases/week, ${bt.start.slice(0, 4)}-${bt.end.slice(0, 4)}. Persistence: ±${bt.mae_persistence.toFixed(1)}`}
          badge={`${gain}% below seasonal naive`}
          badgeType="success"
        />
        <StatCard
          title="Outbreak detection"
          value={`AUC ${bt.outbreak_auc.toFixed(2)}`}
          subtext={`R² ${bt.r2.toFixed(2)} · 80% band held the real count ${pct(bt.coverage80)} of weeks`}
          badge="2019-2024"
          badgeType="info"
        />
      </div>

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <TrendingUp size={20} color="var(--primary)" /> Weekly cholera, hold-out forecasts and alarms
        </h3>
        <p className="muted small" style={{ marginBottom: '0.75rem' }}>
          {bt.description} Model: {bt.model}. Hover for values.
        </p>
        <WeeklyForecastChart backtest={bt.weeks} forecast={fc.horizons} />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '3fr 2fr', gap: '1.5rem' }}>
        <div className="card">
          <h3 style={{ marginBottom: '1rem' }}>Forecasts after the last observed week</h3>
          <div className="table-container">
            <table>
              <thead>
                <tr><th>Ahead</th><th>Week of</th><th>Forecast</th><th>80% interval</th><th>Outbreak chance</th><th>Model</th></tr>
              </thead>
              <tbody>
                {fc.horizons.map((r) => (
                  <tr key={r.horizon_weeks}>
                    <td style={{ fontWeight: 600 }}>{r.horizon_weeks} wk</td>
                    <td>{day(r.week)}</td>
                    <td style={{ fontWeight: 700 }}>{r.expected_cases.toFixed(1)}</td>
                    <td className="muted">{r.interval80[0]}-{r.interval80[1]}</td>
                    <td>{pct(r.p_above_normal)} <span className="muted small">(alarm at {pct(r.alarm_line)})</span></td>
                    <td className="muted small">{r.model.split(' (')[0]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small" style={{ marginTop: '0.75rem' }}>
            Outbreak week: above the 90th percentile of the same weeks in the previous 5 years ({next.outbreak_line} cases now).
          </p>
        </div>

        <div className="card">
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <BellRing size={18} color={alarmOn ? 'var(--danger)' : 'var(--success)'} /> Recommended alarm: {alarmOn ? 'ON' : 'off'}
          </h3>
          {rec ? (
            <p className="muted small" style={{ lineHeight: 1.6 }}>
              {rec.rule} The last observed week had {rec.current_week_cases} cases
              ({rec.current_week_above_line ? 'above' : 'below'} the outbreak line), so the {rec.current_week_above_line ? 'main model' : 'onset model'} decides:
              onset probability {rec.onset_probability} against a line of {rec.onset_alarm_line}.
            </p>
          ) : (
            <p className="muted small">Main model alarm line: {pct(next.alarm_line)}.</p>
          )}
          <h4 style={{ margin: '1rem 0 0.5rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
            <Info size={16} color="var(--info)" /> Read this before using the numbers
          </h4>
          <ul style={{ paddingLeft: '1.1rem', display: 'flex', flexDirection: 'column', gap: '0.5rem', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
            {fc.caveats.map((c) => <li key={c}>{c}</li>)}
          </ul>
        </div>
      </div>
    </div>
  );
}
