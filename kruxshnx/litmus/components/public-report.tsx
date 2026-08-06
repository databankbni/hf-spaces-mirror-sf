'use client';

import * as React from 'react';
import Link from 'next/link';
import { Eye } from 'lucide-react';

import type { TestReport } from '@/lib/testing/types';
import { ResultsDashboard } from '@/components/results-dashboard';
import { SessionVideo, type SessionVideoHandle } from '@/components/session-video';
import { Button } from '@/components/ui/button';

/**
 * Read-only public rendering of a shared report: the full results dashboard with
 * the embedded session video and working ▶ Watch deep-links.
 */
export function PublicReport({ report, viewCount }: { report: TestReport; viewCount: number }) {
  const videoRef = React.useRef<SessionVideoHandle>(null);
  const videoSectionRef = React.useRef<HTMLDivElement>(null);

  function handleWatch(timestampMs: number) {
    videoRef.current?.seek(timestampMs);
    videoSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <Eye className="h-4 w-4" /> {viewCount.toLocaleString()} views
        </span>
        <Button asChild size="default">
          <Link href="/test">Run your own test</Link>
        </Button>
      </div>
      <ResultsDashboard
        report={report}
        onWatch={handleWatch}
        videoSlot={
          report.videoUrl ? (
            <div ref={videoSectionRef}>
              <SessionVideo
                ref={videoRef}
                videoUrl={report.videoUrl}
                durable
                layoutShifts={[]}
                device={report.meta.device}
              />
            </div>
          ) : undefined
        }
      />
    </div>
  );
}
