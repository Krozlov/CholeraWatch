import React, { useEffect, useState } from 'react';
import { fetchHealth } from '../api/client';
import { ShieldAlert, CheckCircle2, Server } from 'lucide-react';

export default function Topbar({ title }) {
  const [backendStatus, setBackendStatus] = useState('checking');

  useEffect(() => {
    fetchHealth().then((res) => {
      if (res.status === 'ok') {
        setBackendStatus('online');
      } else {
        setBackendStatus('offline');
      }
    });
  }, []);

  return (
    <header className="topbar">
      <div className="topbar-title">{title}</div>
      <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', fontSize: '0.85rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
          <Server size={16} color="var(--text-muted)" />
          <span>FastAPI:</span>
          {backendStatus === 'online' ? (
            <span style={{ color: 'var(--success)', display: 'flex', alignItems: 'center', gap: '0.2rem' }}>
              <CheckCircle2 size={14} /> Connected
            </span>
          ) : (
            <span style={{ color: 'var(--warning)', display: 'flex', alignItems: 'center', gap: '0.2rem' }}>
              <ShieldAlert size={14} /> Standby / Offline
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
