import React from 'react';

/**
 * Drip, the water-drop mascot: a plain flat drop with two dot eyes.
 * The mouth follows the season level (quiet months smile, busy months frown slightly).
 */
const MOUTH = {
  low: 'M43 72 Q50 77 57 72',
  moderate: 'M44 73 Q50 75 56 73',
  elevated: 'M44 74 L56 74',
  peak: 'M44 75 Q50 71 56 75',
};

export default function Drip({ mood = 'low', size = 64, animate = true, title }) {
  return (
    <svg width={size} height={size * 1.15} viewBox="0 0 100 115" role="img"
      aria-label={title || `Drip the water drop, ${mood} season`} className={animate ? 'drip' : undefined}>
      <path d="M50 8 C62 30 80 48 80 72 A30 30 0 0 1 20 72 C20 48 38 30 50 8 Z" fill="var(--drip)" />
      <path d="M33 64 A18 18 0 0 1 40 46" fill="none" stroke="var(--drip-shine)" strokeWidth="4" strokeLinecap="round" />
      <circle cx="41" cy="63" r="3.4" fill="var(--drip-ink)" />
      <circle cx="59" cy="63" r="3.4" fill="var(--drip-ink)" />
      <path d={MOUTH[mood] || MOUTH.low} fill="none" stroke="var(--drip-ink)" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}
