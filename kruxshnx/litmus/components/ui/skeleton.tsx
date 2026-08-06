import { cn } from '@/lib/utils';

/** Loading placeholder block; honours reduced-motion via the global pulse. */
function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('animate-pulse rounded-md bg-muted', className)} {...props} />;
}

export { Skeleton };
