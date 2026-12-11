import React from 'react';

/** Decorative sky for the hero card: sun or rain depending on the season level, soft clouds, river waves. */
export default function SkyScene({ level = 'low' }) {
  const sunny = level === 'low' || level === 'moderate';
  const rainy = level === 'elevated' || level === 'peak';
  return (
    <svg className="hero-scene" viewBox="0 0 1000 340" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {sunny && (
        <g opacity={level === 'low' ? 0.9 : 0.55}>
          <circle cx="455" cy="52" r="34" fill="#ffd45c" />
          <circle cx="455" cy="52" r="54" fill="#ffd45c" opacity="0.18" />
        </g>
      )}
      <g className="drift" fill="#ffffff" opacity={rainy ? 0.75 : 0.9}>
        <ellipse cx="400" cy="92" rx="62" ry="20" />
        <ellipse cx="435" cy="80" rx="40" ry="26" />
        <ellipse cx="365" cy="86" rx="32" ry="18" />
      </g>
      <g className="drift-slow" fill="#ffffff" opacity="0.7">
        <ellipse cx="930" cy="30" rx="56" ry="16" />
        <ellipse cx="962" cy="22" rx="32" ry="18" />
      </g>
      {rainy && (
        <g stroke="#6f9fd0" strokeWidth="3" strokeLinecap="round" opacity="0.45">
          {[360, 385, 410, 435, 460].map((x, i) => (
            <line key={x} x1={x} y1={110 + (i % 2) * 12} x2={x - 8} y2={132 + (i % 2) * 12} />
          ))}
        </g>
      )}
      <path d="M0 290 C 120 270, 240 310, 360 290 S 600 270, 720 290 S 900 310, 1000 288 V340 H0Z" fill="#9fcdf2" opacity="0.45" />
      <path d="M0 308 C 150 292, 300 326, 450 308 S 750 292, 900 308 S 980 318, 1000 310 V340 H0Z" fill="#6fb2e8" opacity="0.45" />
    </svg>
  );
}
