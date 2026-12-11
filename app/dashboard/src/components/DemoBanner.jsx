import React from 'react';
import { FlaskConical } from 'lucide-react';

/** Marks pages that can only show synthetic or illustrative data. */
export default function DemoBanner({ children }) {
  return (
    <div className="notice notice-demo" role="note">
      <FlaskConical size={18} />
      <div>
        <strong>Demo page — not real surveillance data.</strong>{' '}
        {children || 'This page uses the synthetic 64-district benchmark panel to show how the interface would work. Real results are on the Overview, Trends and Evidence pages.'}
      </div>
    </div>
  );
}
