import React, { useId } from 'react';

/**
 * Drip, CholeraWatch's water-droplet mascot. Its mood follows the season level:
 * low = happy, moderate = calm smile, elevated = a little worried (holds an umbrella),
 * peak = worried with a sweat drop (holds an umbrella).
 */
export default function Drip({ mood = 'low', size = 96, animate = true, title }) {
  const id = useId().replace(/:/g, '');
  const worried = mood === 'elevated' || mood === 'peak';
  const mouths = {
    low: 'M40 70 Q50 80 60 70',            // big smile
    moderate: 'M42 71 Q50 76 58 71',       // small smile
    elevated: 'M42 73 Q50 70 58 73',       // slight frown
    peak: 'M44 74 Q50 66 56 74',           // worried "o"-ish frown
  };
  return (
    <svg width={size} height={size * 1.2} viewBox="0 0 100 120" role="img" aria-label={title || `Drip the mascot, ${mood} mood`}
      className={animate ? 'drip' : undefined} style={{ overflow: 'visible' }}>
      <defs>
        <linearGradient id={`g${id}`} x1="0" y1="0" x2="0.4" y2="1">
          <stop offset="0" stopColor="#8fd0ff" />
          <stop offset="1" stopColor="#2f86d6" />
        </linearGradient>
      </defs>
      {worried && (
        <g>
          <line x1="86" y1="38" x2="86" y2="92" stroke="#6b5b4a" strokeWidth="3" strokeLinecap="round" />
          <path d="M86 92 q0 6 -6 6" fill="none" stroke="#6b5b4a" strokeWidth="3" strokeLinecap="round" />
          <path d="M60 40 Q86 8 112 40 Q105 34 99 40 Q93 34 86 40 Q79 34 73 40 Q67 34 60 40Z" fill={mood === 'peak' ? '#f0727a' : '#f6b23c'} />
        </g>
      )}
      <ellipse cx="50" cy="112" rx="26" ry="5" fill="#000" opacity="0.08" />
      <path d="M50 6 C 66 30, 84 50, 84 74 A 34 34 0 0 1 16 74 C 16 50, 34 30, 50 6 Z" fill={`url(#g${id})`} />
      <ellipse cx="36" cy="44" rx="6" ry="11" fill="#fff" opacity="0.45" transform="rotate(25 36 44)" />
      <g className={animate ? 'drip-eye' : undefined}>
        <ellipse cx="39" cy="62" rx="4.2" ry="5.4" fill="#16324f" />
        <ellipse cx="61" cy="62" rx="4.2" ry="5.4" fill="#16324f" />
        <circle cx="40.5" cy="60" r="1.5" fill="#fff" />
        <circle cx="62.5" cy="60" r="1.5" fill="#fff" />
      </g>
      {worried && (
        <g stroke="#16324f" strokeWidth="2.2" strokeLinecap="round">
          <line x1="33" y1="52" x2="43" y2="54" />
          <line x1="67" y1="52" x2="57" y2="54" />
        </g>
      )}
      <ellipse cx="31" cy="72" rx="5" ry="3" fill="#ff8fa3" opacity="0.6" />
      <ellipse cx="69" cy="72" rx="5" ry="3" fill="#ff8fa3" opacity="0.6" />
      <path d={mouths[mood] || mouths.low} fill="none" stroke="#16324f" strokeWidth="2.8" strokeLinecap="round" />
      {mood === 'peak' && <path d="M76 46 q4 7 0 10 q-4 -3 0 -10Z" fill="#bfe6ff" stroke="#5aa8e6" strokeWidth="1" />}
    </svg>
  );
}
