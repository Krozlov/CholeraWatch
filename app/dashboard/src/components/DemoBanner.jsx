import React from 'react';
import { FlaskConical } from 'lucide-react';

/** Marks pages that can only show synthetic or illustrative data. */
export default function DemoBanner({ children }) {
  return (
    <div className="notice notice-demo" role="note">
      <FlaskConical size={18} />
      <div>
        <strong>Demo page — not real surveillance data.</strong>{' '}
        {children || 'Bangladesh does not publish weekly cholera counts by district, so this page uses made-up practice data for all 64 districts to show how a district view would work. The real icddr,b results are on the Outlook, History, Model and Evidence pages.'}
      </div>
    </div>
  );
}
