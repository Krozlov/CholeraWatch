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

const navItems = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/map', label: 'Risk Map', icon: Map },
  { to: '/trends', label: 'Trends & Seasonality', icon: TrendingUp },
  { to: '/drivers', label: 'Key Drivers (SHAP)', icon: Cpu },
  { to: '/scenario', label: 'What-If Scenario', icon: Sliders },
  { to: '/investment', label: 'World Bank Overlay', icon: Landmark },
  { to: '/signals', label: 'Outbreak Signals', icon: Radio },
  { to: '/chat', label: 'Ask-the-Data Chat', icon: MessageSquareText },
  { to: '/methods', label: 'Methods & Data', icon: BookOpen },
];

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <Activity size={24} color="#38bdf8" />
        <span className="sidebar-brand">CholeraWatch</span>
      </div>
      <nav className="sidebar-nav">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <Icon size={18} />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>
      <div style={{ padding: '1rem', borderTop: '1px solid var(--border)', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
        Bangladesh National Surveillance<br />
        Decision Support System v0.1
      </div>
    </aside>
  );
}
