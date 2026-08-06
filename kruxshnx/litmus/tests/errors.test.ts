import { describe, expect, it } from 'vitest';

import { apiError, statusForRunErrorCode, toApiError } from '@/lib/errors';
import { RunError } from '@/lib/testing/run-error';

describe('statusForRunErrorCode', () => {
  it('maps run-error codes to HTTP statuses', () => {
    expect(statusForRunErrorCode('invalid-url')).toBe(400);
    expect(statusForRunErrorCode('blocked')).toBe(403);
    expect(statusForRunErrorCode('timeout')).toBe(504);
    expect(statusForRunErrorCode('unreachable')).toBe(502);
    expect(statusForRunErrorCode('navigation-failed')).toBe(502);
    expect(statusForRunErrorCode('internal')).toBe(500);
  });
});

describe('apiError', () => {
  it('returns a sanitized JSON body with status + code', async () => {
    const res = apiError(429, 'rate-limited', 'slow down', { 'Retry-After': '30' });
    expect(res.status).toBe(429);
    expect(res.headers.get('Retry-After')).toBe('30');
    expect(await res.json()).toEqual({ error: 'slow down', code: 'rate-limited' });
  });
});

describe('toApiError', () => {
  it('preserves a RunError code + message (no raw internals leak)', async () => {
    const res = toApiError('test', new RunError('blocked', 'blocked message', 'secret stack'));
    expect(res.status).toBe(403);
    const body = await res.json();
    expect(body).toEqual({ error: 'blocked message', code: 'blocked' });
    expect(JSON.stringify(body)).not.toContain('secret stack');
  });

  it('returns a generic 500 for unknown errors', async () => {
    const res = toApiError('test', new Error('boom'));
    expect(res.status).toBe(500);
    const body = await res.json();
    expect(body.code).toBe('internal');
    expect(body.error).not.toContain('boom');
  });
});
