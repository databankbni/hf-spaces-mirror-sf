'use client';

import { CheckCircle2, AlertTriangle, XCircle, Play, ExternalLink } from 'lucide-react';

import type { CheckResult, CheckStatus } from '@/lib/testing/types';
import { cn, formatTimecode } from '@/lib/utils';
import { Badge, type BadgeProps } from '@/components/ui/badge';

const STATUS_META: Record<
  CheckStatus,
  { Icon: typeof CheckCircle2; badge: BadgeProps['variant']; label: string; color: string }
> = {
  pass: { Icon: CheckCircle2, badge: 'pass', label: 'Pass', color: 'text-severity-pass' },
  warn: { Icon: AlertTriangle, badge: 'warning', label: 'Warning', color: 'text-severity-warning' },
  fail: { Icon: XCircle, badge: 'error', label: 'Fail', color: 'text-severity-error' },
};

function isExternal(reference: string): boolean {
  return /^https?:\/\//i.test(reference);
}

/**
 * One explained check: status icon + title + severity badge, the measured value
 * vs. threshold, a plain explanation, the evidence, and — for dynamic failures
 * with a video moment — a ▶ Watch button that seeks the session video.
 */
export function CheckResultRow({
  check,
  onWatch,
}: {
  check: CheckResult;
  onWatch?: (timestampMs: number) => void;
}) {
  const meta = STATUS_META[check.status];
  const canWatch = check.videoTimestampMs !== undefined && onWatch;

  return (
    <div className="border-b border-border py-3 last:border-b-0">
      <div className="flex items-start gap-3">
        <meta.Icon className={cn('mt-0.5 h-4 w-4 shrink-0', meta.color)} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-sm font-medium">{check.title}</span>
            <Badge variant={meta.badge}>
              <meta.Icon className="h-3 w-3" aria-hidden="true" />
              {meta.label}
            </Badge>
            {canWatch ? (
              <button
                type="button"
                onClick={() => onWatch(check.videoTimestampMs as number)}
                className="inline-flex items-center gap-1 rounded-md bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary transition-colors hover:bg-primary/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              >
                <Play className="h-3 w-3 fill-current" />
                Watch @ {formatTimecode(check.videoTimestampMs as number)}
              </button>
            ) : null}
          </div>

          <p className="mt-1 text-sm text-muted-foreground">{check.explanation}</p>

          {(check.measuredValue || check.threshold) && (
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-mono text-xs">
              {check.measuredValue ? (
                <span>
                  <span className="text-muted-foreground">measured:</span>{' '}
                  <span className={meta.color}>{check.measuredValue}</span>
                </span>
              ) : null}
              {check.threshold ? (
                <span>
                  <span className="text-muted-foreground">target:</span>{' '}
                  <span className="text-foreground">{check.threshold}</span>
                </span>
              ) : null}
            </div>
          )}

          {check.evidence ? (
            <pre className="mt-2 max-w-full overflow-x-auto whitespace-pre-wrap break-words rounded-md border border-border bg-muted/50 px-3 py-2 font-mono text-xs text-muted-foreground">
              {check.evidence}
            </pre>
          ) : null}

          {check.reference ? (
            <div className="mt-2 text-xs">
              {isExternal(check.reference) ? (
                <a
                  href={check.reference}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-primary hover:underline"
                >
                  Reference <ExternalLink className="h-3 w-3" />
                </a>
              ) : (
                <span className="text-muted-foreground">{check.reference}</span>
              )}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
