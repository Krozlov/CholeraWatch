import React, { useEffect, useState } from 'react';
import StatCard from '../components/StatCard';
import Notice from '../components/Notice';
import ForecastChart from '../components/ForecastChart';
import { fetchMonthlyHistory, fetchMonthlyForecast } from '../api/client';
import { TrendingUp, Info } from 'lucide-react';

const RISK_BADGE = { low: 'success', moderate: 'info', high: 'warning', very_high: 'danger' };
const riskWord = (r) => (r ? r.replace('_', ' ').toUpperCase() : '—');
const monthName = (ym) => new Date(`${ym}-01T00:00:00Z`).toLocaleString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' });

export default function Overview() {
  const [history, setHistory] = useState(null);
  const [fc, setFc] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all([fetchMonthlyHistory(), fetchMonthlyForecast(3)]).then(([h, f]) => {
      if (h.error || f.error) { setError(h.error || f.error); return; }
      setHistory(h); setFc(f);
    });
  }, []);

  if (error) return <Notice kind="error">{error}</Notice>;
  if (!history || !fc) return <p className="muted">Loading real monthly data…</p>;

  const next = fc.forecast[0];
  const last = history.months.at(-1);
  const bt = history.backtest;
  const gain = ((1 - bt.mae_sarima / bt.mae_seasonal_naive) * 100).toFixed(0);

  return (
    <div>
      <Notice>
        Real data: monthly culture-confirmed <em>V. cholerae</em> O1 at icddr,b hospitals, {monthName(history.first_month)}–{monthName(history.last_month)} (Das et al., 2023).
        Forecasts start after the last observed month, so they cover early 2022, not today.
      </Notice>

      <div className="grid-kpi">
        <StatCard
          title={`Forecast · ${monthName(next.month)}`}
          value={`${next.predicted_cases.toFixed(0)} cases`}
          subtext={`90% interval ${next.lower.toFixed(0)}–${next.upper.toFixed(0)}`}
          badge={riskWord(next.risk_level)}
          badgeType={RISK_BADGE[next.risk_level]}
        />
        <StatCard
          title={`Last observed · ${monthName(last.date)}`}
          value={`${last.cases} cases`}
          subtext={`Same month a year earlier: ${history.months.at(-13).cases}`}
          badge="Observed"
          badgeType="info"
        />
        <StatCard
          title="Backtest accuracy"
          value={`±${bt.mae_sarima.toFixed(1)}`}
          subtext={`Mean error, cases/month, ${bt.start}–${bt.end}. Seasonal naive: ±${bt.mae_seasonal_naive.toFixed(1)}`}
          badge={`${gain}% lower error`}
          badgeType="success"
        />
        <StatCard
          title="Model"
          value="SARIMA"
          subtext="Best of 9 approaches in leak-free cross-validation"
          badge="Seasonal"
          badgeType="info"
        />
      </div>

      <div className="card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ marginBottom: '0.25rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <TrendingUp size={20} color="var(--primary)" /> Monthly confirmed cholera, backtest and forecast
        </h3>
        <p className="muted small" style={{ marginBottom: '0.75rem' }}>
          Last 6 years shown. Hover for values. {bt.description}
        </p>
        <ForecastChart months={history.months} forecast={fc.forecast} showLast={72} />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '3fr 2fr', gap: '1.5rem' }}>
        <div className="card">
          <h3 style={{ marginBottom: '1rem' }}>Next {fc.forecast.length} months</h3>
          <div className="table-container">
            <table>
              <thead>
                <tr><th>Month</th><th>Forecast</th><th>90% interval</th><th>Same month last year</th><th>Risk</th></tr>
              </thead>
              <tbody>
                {fc.forecast.map((r) => (
                  <tr key={r.month}>
                    <td style={{ fontWeight: 600 }}>{monthName(r.month)}</td>
                    <td style={{ fontWeight: 700 }}>{r.predicted_cases.toFixed(1)}</td>
                    <td className="muted">{r.lower.toFixed(0)}–{r.upper.toFixed(0)}</td>
                    <td>{r.same_month_last_year}</td>
                    <td><span className={`badge badge-${RISK_BADGE[r.risk_level]}`}>{riskWord(r.risk_level)}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small" style={{ marginTop: '0.75rem' }}>{fc.risk_reference}</p>
        </div>

        <div className="card">
          <h3 style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Info size={18} color="var(--info)" /> Read this before using the numbers
          </h3>
          <ul style={{ paddingLeft: '1.1rem', display: 'flex', flexDirection: 'column', gap: '0.6rem', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
            {fc.caveats.map((c) => <li key={c}>{c}</li>)}
          </ul>
          <p className="muted small" style={{ marginTop: '0.75rem' }}>Model: {fc.model}.</p>
        </div>
      </div>
    </div>
  );
}
