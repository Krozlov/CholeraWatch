import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { Droplets } from 'lucide-react';
import { fetchHealth } from '../api/client';

const MAIN = [
  { to: '/', label: 'Outlook' },
  { to: '/history', label: 'History' },
  { to: '/research', label: 'Model' },
  { to: '/evidence', label: 'Evidence' },
  { to: '/chat', label: 'Ask' },
  { to: '/methods', label: 'Methods' },
];

// Pages from the original 64-district design: synthetic data only.
const DEMOS = [
  { to: '/map', label: 'District risk map' },
  { to: '/scenario', label: 'What-if scenario' },
  { to: '/investment', label: 'World Bank overlay' },
  { to: '/signals', label: 'Outbreak text signals' },
];

export default function Header() {
  const [online, setOnline] = useState(null);
  const location = useLocation();
  useEffect(() => { fetchHealth().then((r) => setOnline(r.status === 'ok')); }, []);

  return (
    <header className="header">
      <div className="header-inner">
        <NavLink to="/" className="brand" aria-label="CholeraWatch home">
          <span className="brand-mark"><Droplets size={18} /></span>
          CholeraWatch
        </NavLink>
        <nav className="nav" aria-label="Main">
          {MAIN.map((i) => (
            <NavLink key={i.to} to={i.to} end={i.to === '/'} className={({ isActive }) => (isActive ? 'active' : '')}>
              {i.label}
            </NavLink>
          ))}
          <details className="nav-more" key={location.pathname}>
            <summary>Demos ▾</summary>
            <div className="nav-more-menu">
              <div className="nav-more-note">Original district design · synthetic data</div>
              {DEMOS.map((i) => <NavLink key={i.to} to={i.to}>{i.label}</NavLink>)}
            </div>
          </details>
        </nav>
        <span className={`status-dot ${online ? 'on' : ''}`} title="Connection to the CholeraWatch server">
          <i /> {online == null ? 'Connecting…' : online ? 'Live' : 'Offline'}
        </span>
      </div>
    </header>
  );
}
