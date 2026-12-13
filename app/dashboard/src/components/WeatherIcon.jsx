import React from 'react';
import { Sun, CloudSun, CloudRain, CloudLightning } from 'lucide-react';

// A season level shown the way a weather app shows the sky.
export const LEVELS = {
  low: { label: 'Low season', icon: Sun, color: '#f2b01e', word: 'quiet' },
  moderate: { label: 'Moderate', icon: CloudSun, color: '#e0a21a', word: 'a little busier than usual' },
  elevated: { label: 'Elevated', icon: CloudRain, color: '#3f8ad1', word: 'busier than usual' },
  peak: { label: 'Peak season', icon: CloudLightning, color: '#6b5bc9', word: 'one of the busiest months' },
};

export default function WeatherIcon({ level, size = 48 }) {
  const L = LEVELS[level] || LEVELS.low;
  const Icon = L.icon;
  return <Icon size={size} color={L.color} strokeWidth={1.8} aria-label={L.label} role="img" />;
}

export function LevelChip({ level }) {
  const L = LEVELS[level] || LEVELS.low;
  return <span className={`chip chip-${level}`}>{L.label}</span>;
}
