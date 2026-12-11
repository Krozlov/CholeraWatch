import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Map,
  TrendingUp,
  Cpu,
  Sliders,
  Landmark,
  Radio,
  MessageSquareText,
  Activity,
  BookOpen
} from 'lucide-react';

// Real-data pages first; pages from the original 64-district design, which can
// only show synthetic data, are grouped separately and labelled as demos.
const navSections = [
  {
    title: 'Results',
    items: [
      { to: '/', label: 'Overview', icon: LayoutDashboard },
      { to: '/trends', label: 'Trends & Seasonality', icon: TrendingUp },
      { to: '/drivers', label: 'Evidence', icon: Cpu },
      { to: '/chat', label: 'Ask-the-Data Chat', icon: MessageSquareText },
      { to: '/methods', label: 'Methods & Data', icon: BookOpen },
    ],
  },
  {
    title: 'Original design (demo)',
    note: 'Synthetic data',
    items: [
      { to: '/map', label: 'Risk Map', icon: Map },
      { to: '/scenario', label: 'What-If', icon: Sliders },
      { to: '/investment', label: 'World Bank', icon: Landmark },
      { to: '/signals', label: 'Outbreak Signals', icon: Radio },
    ],
  },
];

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <Activity size={24} color="#38bdf8" />
        <span className="sidebar-brand">CholeraWatch</span>
      </div>
      <nav className="sidebar-nav">
        {navSections.map((section) => (
          <div key={section.title} className="nav-section">
            <div className="nav-section-title">
              {section.title}
              {section.note && <span className="nav-section-note">{section.note}</span>}
            </div>
            {section.items.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/'}
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  <Icon size={18} />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </div>
        ))}
      </nav>
      <div style={{ padding: '1rem', borderTop: '1px solid var(--border)', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
        icddr,b Dhaka Hospital data, 2000–2021<br />
        Decision support only · v1.0
      </div>
    </aside>
  );
}
