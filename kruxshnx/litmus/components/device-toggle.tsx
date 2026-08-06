'use client';

import { Monitor, Smartphone } from 'lucide-react';

import type { RunDevice } from '@/lib/testing/types';
import { cn } from '@/lib/utils';

const OPTIONS = [
  { key: 'desktop', label: 'Desktop', Icon: Monitor },
  { key: 'mobile', label: 'Mobile', Icon: Smartphone },
] as const;

/**
 * Segmented Desktop / Mobile control. Mobile runs emulate a real phone (viewport,
 * touch, mobile UA) with a CPU throttle, and add mobile-specific checks.
 */
export function DeviceToggle({
  value,
  onChange,
  disabled,
}: {
  value: RunDevice;
  onChange: (device: RunDevice) => void;
  disabled?: boolean;
}) {
  return (
    <div
      role="group"
      aria-label="Device profile"
      className="inline-flex rounded-md border border-border bg-card p-0.5"
    >
      {OPTIONS.map((option) => (
        <button
          key={option.key}
          type="button"
          disabled={disabled}
          onClick={() => onChange(option.key)}
          aria-pressed={value === option.key}
          className={cn(
            'inline-flex min-h-11 items-center gap-1.5 rounded px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-60',
            value === option.key
              ? 'bg-primary/15 text-primary'
              : 'text-muted-foreground hover:text-foreground',
          )}
        >
          <option.Icon className="h-4 w-4" />
          {option.label}
        </button>
      ))}
    </div>
  );
}
