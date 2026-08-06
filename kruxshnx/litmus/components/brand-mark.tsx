import { cn } from '@/lib/utils';

/**
 * Litmus brand mark — a precision-caliper-style glyph in solid teal (no
 * gradient), carried over from TestForge. Two jaws closing on a measured gap
 * with a central tick: "an instrument that reports facts."
 */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      role="img"
      aria-label="Litmus"
      className={cn('h-6 w-6 text-primary', className)}
    >
      {/* Caliper beam */}
      <rect x="3" y="10.5" width="18" height="3" rx="1" fill="currentColor" />
      {/* Fixed jaw */}
      <rect x="3" y="4" width="3" height="9" rx="1" fill="currentColor" />
      {/* Sliding jaw */}
      <rect x="14" y="4" width="3" height="9" rx="1" fill="currentColor" />
      {/* Measurement tick / readout */}
      <rect x="9.25" y="14.5" width="1.5" height="5.5" rx="0.75" fill="currentColor" />
    </svg>
  );
}
