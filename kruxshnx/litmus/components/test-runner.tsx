'use client';

import * as React from 'react';
import { toast } from 'sonner';
import {
  Circle,
  Loader2,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Globe,
  Activity,
  Accessibility,
  Search,
} from 'lucide-react';

import type { Category, EngineStatus, ProgressEvent, RunDevice } from '@/lib/testing/types';
import { runTestStream, TestRunError, type RunResult } from '@/lib/client/run-stream';
import { createClient } from '@/lib/supabase/client';
import { saveLocalRun } from '@/lib/local-store';
import { cn } from '@/lib/utils';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { UrlBar } from '@/components/url-bar';
import { ShareButton } from '@/components/share-button';
import { DeviceToggle } from '@/components/device-toggle';
import { LivePreview } from '@/components/live-preview';
import { ResultsDashboard } from '@/components/results-dashboard';
import { SessionVideo, type SessionVideoHandle } from '@/components/session-video';

type StepKey = 'runner' | Category;
interface StepState {
  status: EngineStatus;
  detail?: string;
}

const STEPS: { key: StepKey; label: string; Icon: typeof Globe }[] = [
  { key: 'runner', label: 'Browser session', Icon: Globe },
  { key: 'performance', label: 'Performance', Icon: Activity },
  { key: 'accessibility', label: 'Accessibility', Icon: Accessibility },
  { key: 'seo', label: 'SEO & best practices', Icon: Search },
];

const INITIAL_STEPS: Record<StepKey, StepState> = {
  runner: { status: 'queued' },
  performance: { status: 'queued' },
  accessibility: { status: 'queued' },
  seo: { status: 'queued' },
};

function StatusIcon({ status }: { status: EngineStatus }) {
  if (status === 'running') return <Loader2 className="h-4 w-4 animate-spin text-primary" />;
  if (status === 'done') return <CheckCircle2 className="h-4 w-4 text-severity-pass" />;
  if (status === 'failed') return <XCircle className="h-4 w-4 text-severity-error" />;
  return <Circle className="h-4 w-4 text-muted-foreground/40" />;
}

/**
 * The testing workspace orchestrator. After you hit Run it shows a split view —
 * live per-engine progress on the left, a real live preview of the headless
 * browser on the right. When the run finishes, the checks sit on the left and a
 * seekable session video sticks on the right, so a failed check's ▶ Watch button
 * jumps the video right beside it.
 */
export function TestRunner({ initialUrl = '' }: { initialUrl?: string }) {
  const [phase, setPhase] = React.useState<'idle' | 'running' | 'done' | 'error'>('idle');
  const [device, setDevice] = React.useState<RunDevice>('desktop');
  const [steps, setSteps] = React.useState<Record<StepKey, StepState>>(INITIAL_STEPS);
  const [frameUrl, setFrameUrl] = React.useState<string | null>(null);
  const [result, setResult] = React.useState<RunResult | null>(null);
  const [error, setError] = React.useState<{ code: string; message: string } | null>(null);

  const videoRef = React.useRef<SessionVideoHandle>(null);
  const videoSectionRef = React.useRef<HTMLDivElement>(null);
  const startedRef = React.useRef(false);
  const savedRef = React.useRef<string | null>(null);

  const run = React.useCallback(
    async (url: string) => {
      setPhase('running');
      setResult(null);
      setError(null);
      setFrameUrl(null);
      setSteps({ ...INITIAL_STEPS });

      try {
        const res = await runTestStream(url, {
          device,
          onProgress: (event: ProgressEvent) => {
            setSteps((prev) => ({
              ...prev,
              [event.engine]: { status: event.status, detail: event.detail },
            }));
          },
          onFrame: (frame) => setFrameUrl(frame.dataUrl),
        });
        setResult(res);
        setPhase('done');
      } catch (err) {
        const code = err instanceof TestRunError ? err.code : 'internal';
        const message =
          err instanceof TestRunError ? err.message : 'Something went wrong. Please try again.';
        setError({ code, message });
        setPhase('error');
        setSteps((prev) => {
          const next = { ...prev };
          for (const key of Object.keys(next) as StepKey[]) {
            if (next[key].status === 'running' || next[key].status === 'queued') {
              next[key] = { status: 'failed' };
            }
          }
          return next;
        });
        toast.error(message);
      }
    },
    [device],
  );

  // Auto-run when arriving with ?url=…
  React.useEffect(() => {
    if (initialUrl && !startedRef.current) {
      startedRef.current = true;
      void run(initialUrl);
    }
  }, [initialUrl, run]);

  // Persist each completed run: authed → Postgres (RLS), anonymous → localStorage.
  React.useEffect(() => {
    if (!result || savedRef.current === result.id) return;
    savedRef.current = result.id;
    void (async () => {
      const supabase = createClient();
      if (supabase) {
        const {
          data: { user },
        } = await supabase.auth.getUser();
        if (user) {
          try {
            const res = await fetch('/api/runs', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ report: result.report, videoUrl: result.report.videoUrl }),
            });
            if (res.ok) {
              toast.success('Saved to your history');
              return;
            }
          } catch {
            /* fall through to local */
          }
        }
      }
      saveLocalRun(result.id, result.report, result.report.videoUrl);
      toast.success('Saved to this device');
    })();
  }, [result]);

  function handleWatch(timestampMs: number) {
    videoRef.current?.seek(timestampMs);
    videoSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  const pending = phase === 'running';

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">Test as</span>
          <DeviceToggle value={device} onChange={setDevice} disabled={pending} />
        </div>
        <UrlBar defaultValue={initialUrl} onSubmit={run} pending={pending} />
      </div>

      {phase === 'idle' ? (
        <Card className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <Globe className="h-7 w-7" />
          Enter a URL to run a real performance, accessibility, and SEO audit.
        </Card>
      ) : null}

      {phase === 'running' || phase === 'error' ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="p-4">
            <ul className="space-y-2.5">
              {STEPS.map(({ key, label, Icon }) => {
                const step = steps[key];
                return (
                  <li key={key} className="flex min-w-0 items-center gap-3 text-sm">
                    <StatusIcon status={step.status} />
                    <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
                    <span
                      className={cn(
                        'shrink-0 font-medium',
                        step.status === 'queued' && 'text-muted-foreground',
                      )}
                    >
                      {label}
                    </span>
                    {step.detail ? (
                      <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
                        — {step.detail}
                      </span>
                    ) : null}
                  </li>
                );
              })}
            </ul>
            {phase === 'running' ? (
              <p className="mt-3 text-xs text-muted-foreground">
                Real {device === 'mobile' ? 'mobile' : 'desktop'} headless-browser audit — this
                usually takes a few seconds.
              </p>
            ) : null}
          </Card>

          <LivePreview
            frameUrl={frameUrl}
            device={device}
            caption="Real frames streamed from the headless browser as it loads the page."
          />
        </div>
      ) : null}

      {phase === 'error' && error ? (
        <Card
          role="alert"
          className="flex flex-col items-start gap-3 border-severity-error/30 bg-severity-error/5 p-5"
        >
          <div className="flex items-center gap-2 font-medium text-severity-error">
            <AlertTriangle className="h-5 w-5" />
            Couldn&apos;t complete this test
          </div>
          <p className="text-sm text-muted-foreground">{error.message}</p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setPhase('idle');
              setError(null);
            }}
          >
            Try another URL
          </Button>
        </Card>
      ) : null}

      {phase === 'done' && result ? (
        <div className="space-y-4">
          <div className="flex justify-end">
            <ShareButton report={result.report} />
          </div>
          <ResultsDashboard
            report={result.report}
            onWatch={handleWatch}
            videoSlot={
              <div ref={videoSectionRef}>
                <SessionVideo
                  ref={videoRef}
                  videoUrl={result.report.videoUrl}
                  durable={result.session.durableVideo}
                  layoutShifts={result.session.layoutShifts}
                  device={result.report.meta.device}
                />
              </div>
            }
          />
        </div>
      ) : null}
    </div>
  );
}
