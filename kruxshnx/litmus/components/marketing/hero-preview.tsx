import { Play, CheckCircle2, AlertTriangle, XCircle } from 'lucide-react';

import { cn } from '@/lib/utils';

function MiniGauge({ value, label, color }: { value: number; label: string; color: string }) {
  const radius = 22;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (value / 100) * circumference;
  return (
    <div className="flex flex-col items-center gap-1">
      <div className="relative h-14 w-14">
        <svg viewBox="0 0 56 56" className="h-full w-full -rotate-90">
          <circle
            cx="28"
            cy="28"
            r={radius}
            fill="none"
            strokeWidth="5"
            className="stroke-border"
          />
          <circle
            cx="28"
            cy="28"
            r={radius}
            fill="none"
            strokeWidth="5"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            stroke="currentColor"
            className={color}
          />
        </svg>
        <span
          className={cn(
            'absolute inset-0 flex items-center justify-center font-mono text-sm font-semibold',
            color,
          )}
        >
          {value}
        </span>
      </div>
      <span className="text-[10px] text-muted-foreground">{label}</span>
    </div>
  );
}

const CHECKS = [
  { Icon: CheckCircle2, color: 'text-severity-pass', label: 'LCP', value: '1.2 s' },
  { Icon: CheckCircle2, color: 'text-severity-pass', label: 'Contrast', value: 'AA' },
  {
    Icon: AlertTriangle,
    color: 'text-severity-warning',
    label: 'Meta description',
    value: 'short',
  },
  { Icon: XCircle, color: 'text-severity-error', label: 'Layout shift', value: '0.28' },
];

/**
 * Stylised illustration of the testing workspace — the checks on the left, the
 * session video on the right — used as the hero visual. Decorative, not live data.
 */
export function HeroPreview() {
  return (
    <div
      aria-hidden="true"
      className="w-full overflow-hidden rounded-xl border border-border bg-card shadow-xl"
    >
      {/* window chrome */}
      <div className="flex items-center gap-2 border-b border-border bg-popover px-4 py-2.5">
        <span className="h-2.5 w-2.5 rounded-full bg-severity-error/60" />
        <span className="h-2.5 w-2.5 rounded-full bg-severity-warning/60" />
        <span className="h-2.5 w-2.5 rounded-full bg-severity-pass/60" />
        <span className="ml-2 font-mono text-xs text-muted-foreground">litmus · example.com</span>
      </div>

      <div className="grid gap-3 p-4 sm:grid-cols-2">
        {/* checks */}
        <div className="space-y-2">
          {CHECKS.map((c) => (
            <div
              key={c.label}
              className="flex items-center gap-2 rounded-md border border-border bg-popover px-2.5 py-2"
            >
              <c.Icon className={cn('h-3.5 w-3.5 shrink-0', c.color)} />
              <span className="flex-1 truncate text-xs">{c.label}</span>
              <span className="font-mono text-[10px] text-muted-foreground">{c.value}</span>
            </div>
          ))}
        </div>

        {/* session video pane */}
        <div className="flex flex-col overflow-hidden rounded-md border border-border">
          <div className="flex items-center justify-between bg-popover px-2.5 py-1.5">
            <span className="text-[10px] font-medium text-muted-foreground">Session video</span>
            <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-severity-error">
              <span className="h-1.5 w-1.5 rounded-full bg-severity-error" /> LIVE
            </span>
          </div>
          <div className="relative flex flex-1 items-center justify-center bg-gradient-to-br from-slate-900 to-slate-800 py-8">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-lg">
              <Play className="h-4 w-4 fill-current" />
            </span>
          </div>
          <div className="flex items-center gap-2 bg-popover px-2.5 py-1.5">
            <span className="h-1 flex-1 rounded-full bg-border">
              <span className="block h-full w-1/3 rounded-full bg-primary" />
            </span>
            <span className="font-mono text-[10px] text-muted-foreground">0:04</span>
          </div>
        </div>
      </div>

      {/* gauges — hidden on small screens: this graphic is purely decorative
          (aria-hidden) and this row adds meaningful scroll length for no new
          information once the page stacks to one column. */}
      <div className="hidden items-center justify-around border-t border-border bg-popover px-4 py-3 sm:flex">
        <MiniGauge value={98} label="Performance" color="text-severity-pass" />
        <MiniGauge value={94} label="Accessibility" color="text-severity-pass" />
        <MiniGauge value={86} label="SEO" color="text-severity-warning" />
      </div>
    </div>
  );
}
