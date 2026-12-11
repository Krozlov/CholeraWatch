import React from 'react';

/**
 * One quiet landscape behind the whole page: high clouds, a far tree line with palms,
 * green fields and a river. Colours sit a few shades off the page background so it
 * blends in; dark mode switches to a night version through CSS variables.
 */
const PALMS = [[180, 600], [232, 612], [1330, 596], [1384, 608], [1440, 600]];

function Palm({ x, y }) {
  return (
    <g transform={`translate(${x} ${y})`} fill="var(--bd-tree)">
      <path d="M-2 0 Q2 -40 6 -78 L10 -78 Q6 -40 3 0 Z" />
      <path d="M8 -78 q-22 -6 -40 6 q20 -16 40 -6z M8 -78 q22 -6 40 6 q-20 -16 -40 -6z
               M8 -78 q-14 -18 -34 -16 q18 -6 34 16z M8 -78 q14 -18 34 -16 q-18 -6 -34 16z" />
    </g>
  );
}

export default function Backdrop() {
  return (
    <svg className="backdrop" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
      <g className="night-only" fill="var(--bd-star)">
        {[[90, 90], [260, 160], [420, 70], [610, 130], [980, 80], [1170, 150], [1330, 60], [1500, 130], [760, 40], [1420, 230], [140, 260]].map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={i % 3 ? 1.4 : 2} />
        ))}
      </g>
      <g fill="var(--bd-cloud)" className="bd-drift">
        <path d="M120 210 h170 a26 26 0 0 0 -30 -34 a40 40 0 0 0 -72 -8 a30 30 0 0 0 -50 18 a22 22 0 0 0 -18 24z" />
        <path d="M1250 170 h200 a30 30 0 0 0 -36 -38 a46 46 0 0 0 -84 -8 a32 32 0 0 0 -56 22 a24 24 0 0 0 -24 24z" />
        <path d="M760 110 h120 a20 20 0 0 0 -24 -26 a30 30 0 0 0 -54 -4 a22 22 0 0 0 -42 30z" />
      </g>
      {/* far tree line */}
      <path d="M0 640 Q120 600 240 622 T480 616 T720 628 T960 612 T1200 624 T1440 610 T1600 622 V900 H0Z" fill="var(--bd-far)" />
      {PALMS.map(([x, y]) => <Palm key={x} x={x} y={y} />)}
      {/* fields */}
      <path d="M0 690 Q260 660 520 684 T1040 676 T1600 688 V900 H0Z" fill="var(--bd-field)" />
      <path d="M0 690 Q260 660 520 684 T1040 676 T1600 688" fill="none" stroke="var(--bd-field-line)" strokeWidth="2" />
      {/* river */}
      <path d="M0 760 Q400 730 800 752 T1600 746 V900 H0Z" fill="var(--bd-river)" />
      <g fill="none" stroke="var(--bd-ripple)" strokeWidth="2.5" strokeLinecap="round">
        <path d="M140 800 q20 -6 40 0" /><path d="M420 830 q24 -7 48 0" /><path d="M700 795 q18 -5 36 0" />
        <path d="M1010 825 q24 -7 48 0" /><path d="M1290 800 q20 -6 40 0" /><path d="M1480 838 q18 -5 36 0" />
      </g>
    </svg>
  );
}
