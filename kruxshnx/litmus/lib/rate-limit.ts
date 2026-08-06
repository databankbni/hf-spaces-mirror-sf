/**
 * In-memory fixed-window rate limiter. Ephemeral and per-process — fine for a
 * single long-running container (v1). A shared store (Redis/Upstash) is the
 * documented v2 scaling step for multi-instance deployments.
 */

interface Bucket {
  count: number;
  resetAt: number;
}

const store = new Map<string, Bucket>();
const MAX_TRACKED_KEYS = 10_000;

export interface RateLimitOptions {
  /** Max requests allowed within the window. */
  limit: number;
  /** Window length in milliseconds. */
  windowMs: number;
}

export interface RateLimitResult {
  allowed: boolean;
  limit: number;
  remaining: number;
  /** Seconds until the window resets (for the `Retry-After` header). */
  retryAfterSec: number;
  /** Epoch ms when the current window resets. */
  resetAt: number;
}

/** Drop expired buckets if the store has grown large (cheap GC). */
function pruneIfNeeded(now: number): void {
  if (store.size < MAX_TRACKED_KEYS) return;
  for (const [key, bucket] of store) {
    if (now >= bucket.resetAt) store.delete(key);
  }
}

/**
 * Record a hit for `key` and report whether it is allowed under the limit.
 */
export function rateLimit(key: string, options: RateLimitOptions): RateLimitResult {
  const { limit, windowMs } = options;
  const now = Date.now();
  pruneIfNeeded(now);

  const bucket = store.get(key);
  if (!bucket || now >= bucket.resetAt) {
    const resetAt = now + windowMs;
    store.set(key, { count: 1, resetAt });
    return { allowed: true, limit, remaining: limit - 1, retryAfterSec: 0, resetAt };
  }

  if (bucket.count >= limit) {
    return {
      allowed: false,
      limit,
      remaining: 0,
      retryAfterSec: Math.max(1, Math.ceil((bucket.resetAt - now) / 1000)),
      resetAt: bucket.resetAt,
    };
  }

  bucket.count += 1;
  return {
    allowed: true,
    limit,
    remaining: limit - bucket.count,
    retryAfterSec: 0,
    resetAt: bucket.resetAt,
  };
}

/**
 * Derive a stable client key from a request's forwarding headers, falling back
 * to a shared bucket when no IP is available (better to over-limit than to leak
 * an unlimited path).
 */
export function clientKeyFromRequest(request: Request): string {
  const forwarded = request.headers.get('x-forwarded-for');
  if (forwarded) {
    const first = forwarded.split(',')[0]?.trim();
    if (first) return first;
  }
  return request.headers.get('x-real-ip')?.trim() || 'anonymous';
}

/** Test-only: clear all rate-limit state. */
export function __resetRateLimiter(): void {
  store.clear();
}
