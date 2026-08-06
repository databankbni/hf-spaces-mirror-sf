'use client';

import * as React from 'react';

import { cn } from '@/lib/utils';
import { scoreBand } from '@/lib/utils';

const BAND_COLOR: Record<string, string> = {
  good: 'text-severity-pass',
  'needs-work': 'text-severity-warning',
  poor: 'text-severity-error',
};

const BAND_LABEL: Record<string, string> = {
  good: 'Good',
  'needs-work': 'Needs work',
  poor: 'Poor',
};

/**
 * A circular 0–100 score gauge. Colour follows the health band (green/amber/red)
 * and is always paired with a text band label — never colour alone.
 */
export function ScoreGauge({
  score,
  label,
  size = 132,
}: {
  score: number;
  label: string;
  size?: number;
}) {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const band = scoreBand(clamped);
  const radius = 52;
  const circumference = 2 * Math.PI * radius;

  const [progress, setProgress] = React.useState(0);
  React.useEffect(() => {
    const id = requestAnimationFrame(() => setProgress(clamped));
    return () => cancelAnimationFrame(id);
  }, [clamped]);

  const offset = circumference - (progress / 100) * circumference;

  return (
    <div className="flex flex-col items-center gap-2">
      <div className="relative" style={{ width: size, height: size }}>
        <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90" aria-hidden="true">
          <circle
            cx="60"
            cy="60"
            r={radius}
            fill="none"
            strokeWidth="10"
            className="stroke-border"
          />
          <circle
            cx="60"
            cy="60"
            r={radius}
            fill="none"
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className={cn('transition-[stroke-dashoffset] duration-700 ease-out', BAND_COLOR[band])}
            stroke="currentColor"
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className={cn('font-mono text-3xl font-semibold tabular-nums', BAND_COLOR[band])}>
            {clamped}
          </span>
          <span className="text-xs text-muted-foreground">/ 100</span>
        </div>
      </div>
      <div className="text-center">
        <div className="text-sm font-medium capitalize">{label}</div>
        <div className={cn('text-xs font-medium', BAND_COLOR[band])}>{BAND_LABEL[band]}</div>
      </div>
      <span className="sr-only">
        {label} score {clamped} out of 100, rated {BAND_LABEL[band]}.
      </span>
    </div>
  );
}
