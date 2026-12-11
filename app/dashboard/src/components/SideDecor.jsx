import React from 'react';
import Drip from './Drip';

/**
 * Cute decorations for the empty space left and right of the page on wide screens.
 * Purely decorative: hidden from screen readers, ignores the mouse, hidden below 1360px.
 */

function RainCloud() {
  return (
    <svg viewBox="0 0 140 110" width="140" height="110" className="sd-float">
      <g fill="var(--cloud)" stroke="var(--sd-outline)" strokeWidth="2">
        <path d="M30 70 a20 20 0 0 1 4-39 a28 28 0 0 1 52-8 a22 22 0 0 1 26 22 a17 17 0 0 1-4 33 H34 a17 17 0 0 1-4-8z" />
      </g>
      <circle cx="58" cy="52" r="3" fill="var(--sd-face)" />
      <circle cx="82" cy="52" r="3" fill="var(--sd-face)" />
      <path d="M63 61 q7 6 14 0" fill="none" stroke="var(--sd-face)" strokeWidth="2.5" strokeLinecap="round" />
      <ellipse cx="50" cy="60" rx="5" ry="3" fill="#ff8fa3" opacity="0.5" />
      <ellipse cx="90" cy="60" rx="5" ry="3" fill="#ff8fa3" opacity="0.5" />
      {[44, 70, 96].map((x, i) => (
        <path key={x} className="sd-rain" style={{ animationDelay: `${i * 0.5}s` }}
          d={`M${x} 84 q-4 7 0 10 q4-3 0-10z`} fill="var(--sd-water)" />
      ))}
    </svg>
  );
}

function LilyPond() {
  return (
    <svg viewBox="0 0 160 110" width="160" height="110">
      <ellipse cx="80" cy="82" rx="74" ry="20" fill="var(--wave-2)" />
      <ellipse cx="80" cy="82" rx="58" ry="13" fill="var(--wave-1)" />
      <g className="sd-bob">
        <path d="M36 80 a24 9 0 1 0 40 -4 l-14 4z" fill="var(--sd-leaf)" />
        {/* shapla, the water lily of Bangladesh */}
        <g transform="translate(104 70)">
          <path d="M0 0 q-12-14 -4-26 q4 12 4 26z" fill="var(--sd-petal)" />
          <path d="M0 0 q12-14 4-26 q-4 12 -4 26z" fill="var(--sd-petal)" />
          <path d="M0 0 q-20-6 -20-18 q12 4 20 18z" fill="var(--sd-petal-2)" />
          <path d="M0 0 q20-6 20-18 q-12 4 -20 18z" fill="var(--sd-petal-2)" />
          <path d="M0 0 q-5-18 0-30 q5 12 0 30z" fill="var(--sd-petal)" />
          <circle cx="0" cy="-4" r="3.5" fill="#ffd45c" />
        </g>
        {/* a little frog on the pad */}
        <g transform="translate(56 64)">
          <ellipse cx="0" cy="8" rx="13" ry="9" fill="#7cc576" />
          <circle cx="-6" cy="-1" r="5" fill="#7cc576" /><circle cx="6" cy="-1" r="5" fill="#7cc576" />
          <circle cx="-6" cy="-1" r="2.6" fill="#fff" /><circle cx="6" cy="-1" r="2.6" fill="#fff" />
          <circle cx="-6" cy="-0.6" r="1.3" fill="#16324f" /><circle cx="6" cy="-0.6" r="1.3" fill="#16324f" />
          <path d="M-5 10 q5 4 10 0" fill="none" stroke="#2f6b3a" strokeWidth="1.6" strokeLinecap="round" />
          <ellipse cx="-9" cy="8" rx="2.5" ry="1.5" fill="#ff8fa3" opacity="0.6" />
          <ellipse cx="9" cy="8" rx="2.5" ry="1.5" fill="#ff8fa3" opacity="0.6" />
        </g>
      </g>
    </svg>
  );
}

function Bubbles() {
  return (
    <svg viewBox="0 0 120 120" width="120" height="120">
      {[[30, 100, 10, 0], [70, 108, 7, 1.2], [92, 96, 12, 2.1], [50, 112, 5, 0.6], [16, 110, 6, 2.8]].map(([x, y, r, d]) => (
        <g key={`${x}${y}`} className="sd-bubble" style={{ animationDelay: `${d}s` }}>
          <circle cx={x} cy={y} r={r} fill="none" stroke="var(--sd-water)" strokeWidth="2" opacity="0.7" />
          <circle cx={x - r * 0.35} cy={y - r * 0.35} r={r * 0.25} fill="#fff" opacity="0.8" />
        </g>
      ))}
    </svg>
  );
}

function SunMoon() {
  return (
    <svg viewBox="0 0 120 120" width="120" height="120">
      <g className="day-only">
        <g className="sd-spin">
          {Array.from({ length: 8 }, (_, i) => (
            <rect key={i} x="57" y="6" width="6" height="16" rx="3" fill="#ffc83d" transform={`rotate(${i * 45} 60 60)`} />
          ))}
        </g>
        <circle cx="60" cy="60" r="28" fill="#ffd45c" />
        <circle cx="51" cy="57" r="3" fill="#7a4b00" /><circle cx="69" cy="57" r="3" fill="#7a4b00" />
        <path d="M52 66 q8 7 16 0" fill="none" stroke="#7a4b00" strokeWidth="2.5" strokeLinecap="round" />
        <ellipse cx="44" cy="66" rx="5" ry="3" fill="#ff8fa3" opacity="0.6" /><ellipse cx="76" cy="66" rx="5" ry="3" fill="#ff8fa3" opacity="0.6" />
      </g>
      <g className="night-only">
        {[[18, 20], [100, 30], [96, 96], [22, 92], [60, 12]].map(([x, y], i) => (
          <path key={i} className="twinkle" style={{ animationDelay: `${i * 0.7}s` }}
            d={`M${x} ${y - 6} l1.8 4.2 4.2 1.8 -4.2 1.8 -1.8 4.2 -1.8 -4.2 -4.2 -1.8 4.2 -1.8z`} fill="#fff6c8" />
        ))}
        <circle cx="60" cy="60" r="28" fill="#f6efc9" />
        <circle cx="74" cy="50" r="26" fill="var(--sky-top)" />
        <path d="M44 62 q5 4 10 0" fill="none" stroke="#7a6a3a" strokeWidth="2.2" strokeLinecap="round" />
        <path d="M42 54 q3 -2 6 0" fill="none" stroke="#7a6a3a" strokeWidth="2" strokeLinecap="round" />
      </g>
    </svg>
  );
}

function Kite() {
  return (
    <svg viewBox="0 0 130 190" width="130" height="190">
      <g className="sd-sway">
        <path d="M65 10 L100 50 L65 100 L30 50 Z" fill="var(--sd-kite-1)" />
        <path d="M65 10 L65 100 L30 50 Z" fill="var(--sd-kite-2)" />
        <path d="M30 50 H100 M65 10 V100" stroke="#ffffff" strokeWidth="2" opacity="0.7" />
        <circle cx="56" cy="46" r="3" fill="#16324f" /><circle cx="74" cy="46" r="3" fill="#16324f" />
        <path d="M58 56 q7 6 14 0" fill="none" stroke="#16324f" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M65 100 q-14 18 4 34 q16 16 -2 36" fill="none" stroke="var(--sd-outline)" strokeWidth="2" />
        {[[60, 118], [70, 140], [62, 162]].map(([x, y], i) => (
          <path key={i} d={`M${x} ${y} l-7 -5 v10z M${x} ${y} l7 -5 v10z`} fill={i % 2 ? 'var(--sd-kite-1)' : 'var(--sd-kite-2)'} />
        ))}
      </g>
    </svg>
  );
}

function JumpingFish() {
  return (
    <svg viewBox="0 0 150 110" width="150" height="110">
      <path d="M0 86 q19-10 37 0 t38 0 t38 0 t37 0 V110 H0z" fill="var(--wave-2)" />
      <path d="M0 96 q19-8 37 0 t38 0 t38 0 t37 0 V110 H0z" fill="var(--wave-1)" />
      <g className="sd-jump">
        <g transform="translate(75 60)">
          <path d="M-22 0 q20 -18 40 0 q-20 18 -40 0z" fill="#ff9f5a" />
          <path d="M18 0 l14 -11 v22z" fill="#ff8040" />
          <circle cx="-12" cy="-3" r="2.6" fill="#16324f" />
          <path d="M-18 5 q3 2 6 0" fill="none" stroke="#16324f" strokeWidth="1.5" strokeLinecap="round" />
          <path d="M-2 -8 q4 8 0 16" fill="none" stroke="#ffd0a8" strokeWidth="2" />
        </g>
      </g>
      <circle className="sd-splash" cx="52" cy="82" r="3" fill="var(--sd-water)" />
      <circle className="sd-splash" style={{ animationDelay: '0.3s' }} cx="98" cy="80" r="2.5" fill="var(--sd-water)" />
    </svg>
  );
}

function Soap() {
  return (
    <svg viewBox="0 0 140 110" width="140" height="110">
      {[[38, 30, 9, 0], [62, 18, 6, 0.8], [96, 26, 11, 1.6], [80, 8, 5, 2.4]].map(([x, y, r, d]) => (
        <g key={`${x}${y}`} className="sd-bubble-soft" style={{ animationDelay: `${d}s` }}>
          <circle cx={x} cy={y + 10} r={r} fill="var(--sd-soap-bubble)" stroke="var(--sd-water)" strokeWidth="1.5" opacity="0.85" />
          <circle cx={x - r * 0.35} cy={y + 10 - r * 0.35} r={r * 0.25} fill="#fff" />
        </g>
      ))}
      <rect x="28" y="56" width="84" height="44" rx="16" fill="var(--sd-soap)" />
      <rect x="34" y="60" width="72" height="12" rx="6" fill="#ffffff" opacity="0.45" />
      <circle cx="58" cy="80" r="3" fill="#16324f" /><circle cx="82" cy="80" r="3" fill="#16324f" />
      <path d="M62 88 q8 6 16 0" fill="none" stroke="#16324f" strokeWidth="2.4" strokeLinecap="round" />
      <ellipse cx="50" cy="88" rx="5" ry="3" fill="#ff8fa3" opacity="0.6" /><ellipse cx="90" cy="88" rx="5" ry="3" fill="#ff8fa3" opacity="0.6" />
    </svg>
  );
}

export default function SideDecor() {
  return (
    <div className="side-decor" aria-hidden="true">
      <div className="side-col side-left">
        <RainCloud />
        <div className="sd-buddy">
          <Drip mood="low" size={64} />
          <span className="sd-note">Boil it or treat it!</span>
        </div>
        <LilyPond />
        <Bubbles />
      </div>
      <div className="side-col side-right">
        <SunMoon />
        <Kite />
        <JumpingFish />
        <div className="sd-buddy">
          <Soap />
          <span className="sd-note">Wash with soap!</span>
        </div>
      </div>
    </div>
  );
}
