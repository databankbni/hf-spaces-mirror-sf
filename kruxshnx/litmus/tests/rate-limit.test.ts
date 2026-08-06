import { beforeEach, describe, expect, it } from 'vitest';

import { __resetRateLimiter, clientKeyFromRequest, rateLimit } from '@/lib/rate-limit';

describe('rateLimit', () => {
  beforeEach(() => {
    __resetRateLimiter();
  });

  it('allows up to the limit, then blocks with a Retry-After', () => {
    const opts = { limit: 3, windowMs: 60_000 };
    expect(rateLimit('k', opts).allowed).toBe(true);
    expect(rateLimit('k', opts).allowed).toBe(true);
    const third = rateLimit('k', opts);
    expect(third.allowed).toBe(true);
    expect(third.remaining).toBe(0);

    const blocked = rateLimit('k', opts);
    expect(blocked.allowed).toBe(false);
    expect(blocked.retryAfterSec).toBeGreaterThan(0);
    expect(blocked.retryAfterSec).toBeLessThanOrEqual(60);
  });

  it('tracks keys independently', () => {
    const opts = { limit: 1, windowMs: 60_000 };
    expect(rateLimit('a', opts).allowed).toBe(true);
    expect(rateLimit('a', opts).allowed).toBe(false);
    expect(rateLimit('b', opts).allowed).toBe(true);
  });
});

describe('clientKeyFromRequest', () => {
  it('uses the first x-forwarded-for entry', () => {
    const req = new Request('http://x', { headers: { 'x-forwarded-for': '1.2.3.4, 5.6.7.8' } });
    expect(clientKeyFromRequest(req)).toBe('1.2.3.4');
  });

  it('falls back to x-real-ip then a shared bucket', () => {
    expect(
      clientKeyFromRequest(new Request('http://x', { headers: { 'x-real-ip': '9.9.9.9' } })),
    ).toBe('9.9.9.9');
    expect(clientKeyFromRequest(new Request('http://x'))).toBe('anonymous');
  });
});
