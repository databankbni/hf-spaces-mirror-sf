'use client';

import * as React from 'react';
import { CartesianGrid, Line, LineChart, Legend, Tooltip, XAxis, YAxis } from 'recharts';

import type { SavedRunSummary } from '@/lib/history';

const SERIES = [
  { key: 'performance', label: 'Performance', color: 'hsl(var(--primary))' },
  { key: 'accessibility', label: 'Accessibility', color: 'hsl(var(--severity-info))' },
  { key: 'seo', label: 'SEO', color: 'hsl(var(--severity-warning))' },
] as const;

const HEIGHT = 256;

/**
 * Score trend over time for one site. Uses an explicit ResizeObserver-measured
 * width instead of Recharts' ResponsiveContainer (which can fail to measure /
 * loop). Theme-aware via CSS variables; animation respects reduced-motion.
 */
export function TrendChart({ runs }: { runs: SavedRunSummary[] }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const [width, setWidth] = React.useState(0);

  React.useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => setWidth(el.clientWidth);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const data = [...runs]
    .sort((a, b) => a.testedAt - b.testedAt)
    .map((r) => ({
      date: new Date(r.testedAt).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
      performance: r.performance,
      accessibility: r.accessibility,
      seo: r.seo,
    }));

  return (
    <div
      ref={ref}
      className="w-full animate-fade-in"
      style={{ height: HEIGHT }}
      role="img"
      aria-label="Line chart of performance, accessibility and SEO scores over time"
    >
      {width > 0 ? (
        <LineChart
          width={width}
          height={HEIGHT}
          data={data}
          margin={{ top: 8, right: 16, bottom: 4, left: -16 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 12, fill: 'hsl(var(--muted-foreground))' }}
            stroke="hsl(var(--border))"
          />
          <YAxis
            domain={[0, 100]}
            tick={{ fontSize: 12, fill: 'hsl(var(--muted-foreground))' }}
            stroke="hsl(var(--border))"
          />
          <Tooltip
            contentStyle={{
              background: 'hsl(var(--popover))',
              border: '1px solid hsl(var(--border))',
              borderRadius: 8,
              fontSize: 12,
              color: 'hsl(var(--popover-foreground))',
            }}
          />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          {SERIES.map((s) => (
            <Line
              key={s.key}
              type="monotone"
              dataKey={s.key}
              name={s.label}
              stroke={s.color}
              strokeWidth={2}
              dot={{ r: 3 }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      ) : null}
    </div>
  );
}
