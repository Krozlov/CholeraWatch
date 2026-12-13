import React from 'react';
import { AlertTriangle, Info } from 'lucide-react';

export default function Notice({ kind = 'info', children }) {
  const Icon = kind === 'error' ? AlertTriangle : Info;
  return (
    <div className={`notice notice-${kind}`} role={kind === 'error' ? 'alert' : 'note'}>
      <Icon size={18} />
      <div>{children}</div>
    </div>
  );
}
