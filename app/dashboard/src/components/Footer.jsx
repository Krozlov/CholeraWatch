import React from 'react';

export default function Footer() {
  return (
    <footer className="footer">
      <svg className="footer-waves" viewBox="0 0 1440 60" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 30 C 180 5, 360 55, 540 30 S 900 5, 1080 30 S 1350 55, 1440 30 V60 H0Z" fill="var(--wave-1)" />
        <path d="M0 40 C 200 20, 400 60, 600 40 S 1000 20, 1200 40 S 1380 55, 1440 42 V60 H0Z" fill="var(--wave-2)" />
      </svg>
      <div className="footer-inner">
        <div>
          <span>Cholera data: icddr,b Dhaka Hospital weekly, 1996-2024 (Monir et al., 2026) · Climate: NASA POWER, NOAA PSL · River flow: GloFAS via Open-Meteo</span>
          <span>Photos: Wikimedia Commons (credited under each photo). Decision support only. Not official guidance.</span>
        </div>
      </div>
    </footer>
  );
}
