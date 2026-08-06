'use client';

import * as React from 'react';
import { Play, Pause, Video, Clapperboard } from 'lucide-react';

import type { RunDevice } from '@/lib/testing/types';
import { cn, formatTimecode } from '@/lib/utils';
import { Badge } from '@/components/ui/badge';

export interface SessionVideoHandle {
  /** Seek the player to a millisecond offset and start playing. */
  seek: (timestampMs: number) => void;
}

interface SessionVideoProps {
  videoUrl?: string;
  durable: boolean | null;
  layoutShifts: { timestampMs: number; value: number }[];
  device?: RunDevice;
}

/**
 * HTML5 session-video player with custom controls and programmatic seeking.
 * The parent holds a ref and calls `seek(ms)` when a failed dynamic check's
 * ▶ Watch button is clicked, jumping to the moment it happened. Layout-shift
 * moments are marked on the scrubber.
 */
export const SessionVideo = React.forwardRef<SessionVideoHandle, SessionVideoProps>(
  function SessionVideo({ videoUrl, durable, layoutShifts, device = 'desktop' }, ref) {
    const videoRef = React.useRef<HTMLVideoElement>(null);
    const [playing, setPlaying] = React.useState(false);
    const [current, setCurrent] = React.useState(0);
    const [duration, setDuration] = React.useState(0);

    React.useImperativeHandle(ref, () => ({
      seek(timestampMs: number) {
        const video = videoRef.current;
        if (!video) return;
        video.currentTime = Math.max(0, timestampMs / 1000);
        void video.play().catch(() => undefined);
      },
    }));

    if (!videoUrl) {
      return (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
          <Video className="h-6 w-6" />
          <p>No session video was kept for this run.</p>
        </div>
      );
    }

    function togglePlay() {
      const video = videoRef.current;
      if (!video) return;
      if (video.paused) void video.play();
      else video.pause();
    }

    function onScrub(event: React.ChangeEvent<HTMLInputElement>) {
      const video = videoRef.current;
      if (!video) return;
      video.currentTime = Number(event.target.value);
    }

    const durationMs = duration * 1000;

    return (
      <div className="overflow-hidden rounded-lg border border-border bg-card">
        <div className="flex items-center justify-between border-b border-border px-4 py-2">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Clapperboard className="h-4 w-4 text-primary" />
            Session recording
          </div>
          <Badge variant={durable ? 'pass' : 'secondary'}>
            {durable ? 'Saved' : durable === false ? 'Temporary' : 'Recorded'}
          </Badge>
        </div>

        <video
          ref={videoRef}
          src={videoUrl}
          preload="metadata"
          playsInline
          className={cn(
            'w-full bg-black',
            device === 'mobile' ? 'mx-auto max-h-[70vh] w-auto sm:max-h-[80vh]' : 'aspect-video',
          )}
          onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
          onTimeUpdate={(e) => setCurrent(e.currentTarget.currentTime)}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onClick={togglePlay}
        />

        <div className="flex items-center gap-3 px-4 py-3">
          <button
            type="button"
            onClick={togglePlay}
            aria-label={playing ? 'Pause' : 'Play'}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground transition-colors hover:bg-primary-hover"
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 fill-current" />}
          </button>

          <div className="relative flex-1">
            <input
              type="range"
              min={0}
              max={duration || 0}
              step={0.05}
              value={current}
              onChange={onScrub}
              aria-label="Seek video"
              className="h-3 w-full cursor-pointer appearance-none rounded-full bg-border accent-primary"
            />
            {/* Layout-shift markers */}
            {durationMs > 0
              ? layoutShifts.map((shift, i) => (
                  <span
                    key={`${shift.timestampMs}-${i}`}
                    title={`Layout shift (${shift.value.toFixed(3)}) at ${formatTimecode(shift.timestampMs)}`}
                    className="pointer-events-none absolute top-1/2 h-3 w-0.5 -translate-y-1/2 bg-severity-warning"
                    style={{ left: `${Math.min(100, (shift.timestampMs / durationMs) * 100)}%` }}
                  />
                ))
              : null}
          </div>

          <div className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
            {formatTimecode(current * 1000)} / {formatTimecode(durationMs)}
          </div>
        </div>

        <p className={cn('px-4 pb-3 text-xs text-muted-foreground')}>
          Watch the run, or use a failed check&apos;s ▶ Watch button to jump to the moment it
          happened. Amber ticks mark layout shifts.
        </p>
      </div>
    );
  },
);
