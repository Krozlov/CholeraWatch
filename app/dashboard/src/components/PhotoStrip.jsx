import React, { useEffect, useState } from 'react';

// Photos of Dhaka and Bangladesh's rivers (Wikimedia Commons, CC licences), each with its credit.
// Reads /photos/credits.json written by scripts/fetch_photos.py; shows nothing if the photos are absent.
const ORDER = ['buriganga_boats.jpg', 'flood_sariakandi.jpg', 'jamuna_sirajganj.jpg'];

export default function PhotoStrip() {
  const [credits, setCredits] = useState(null);
  useEffect(() => {
    fetch('/photos/credits.json').then((r) => (r.ok ? r.json() : null)).then(setCredits).catch(() => setCredits(null));
  }, []);
  if (!credits) return null;
  const items = ORDER.filter((n) => credits[n]);
  if (!items.length) return null;
  return (
    <section className="photo-strip" aria-label="Where the data come from">
      <h2 className="section-title">Where the data come from</h2>
      <div className="photo-grid">
        {items.map((n) => (
          <figure key={n} className="photo-card">
            <img src={`/photos/${n}`} alt={credits[n].caption} loading="lazy" />
            <figcaption>
              <span>{credits[n].caption}</span>
              <a href={credits[n].source} target="_blank" rel="noreferrer">
                {credits[n].artist}, {credits[n].license}
              </a>
            </figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}
