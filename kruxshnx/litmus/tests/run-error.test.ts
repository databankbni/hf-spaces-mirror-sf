import { describe, expect, it } from 'vitest';

import {
  RunError,
  blockedError,
  classifyNavigationError,
  isRunError,
} from '@/lib/testing/run-error';

describe('RunError', () => {
  it('carries a code, message, and optional internal detail', () => {
    const err = new RunError('timeout', 'too slow', 'raw stack');
    expect(err).toBeInstanceOf(Error);
    expect(err.code).toBe('timeout');
    expect(err.message).toBe('too slow');
    expect(err.internalDetail).toBe('raw stack');
    expect(isRunError(err)).toBe(true);
    expect(isRunError(new Error('x'))).toBe(false);
  });
});

describe('classifyNavigationError', () => {
  const url = 'https://example.com/';

  it('classifies Playwright timeouts', () => {
    const err = Object.assign(new Error('Timeout 30000ms exceeded'), { name: 'TimeoutError' });
    expect(classifyNavigationError(err, url).code).toBe('timeout');
  });

  it('classifies DNS / connection failures as unreachable', () => {
    expect(classifyNavigationError(new Error('net::ERR_NAME_NOT_RESOLVED'), url).code).toBe(
      'unreachable',
    );
    expect(classifyNavigationError(new Error('getaddrinfo ENOTFOUND foo'), url).code).toBe(
      'unreachable',
    );
    expect(classifyNavigationError(new Error('net::ERR_CONNECTION_REFUSED'), url).code).toBe(
      'unreachable',
    );
  });

  it('classifies certificate failures', () => {
    expect(classifyNavigationError(new Error('net::ERR_CERT_DATE_INVALID'), url).code).toBe(
      'navigation-failed',
    );
  });

  it('falls back to navigation-failed for unknown errors', () => {
    expect(classifyNavigationError(new Error('something weird'), url).code).toBe(
      'navigation-failed',
    );
  });

  it('keeps the raw message as internal detail, never invents results', () => {
    const err = classifyNavigationError(new Error('net::ERR_NAME_NOT_RESOLVED'), url);
    expect(err.internalDetail).toContain('ERR_NAME_NOT_RESOLVED');
    expect(err.message).not.toContain('ERR_NAME_NOT_RESOLVED');
  });
});

describe('blockedError', () => {
  it('reports the status honestly and states we do not bypass blocks', () => {
    const err = blockedError(403, 'https://example.com/');
    expect(err.code).toBe('blocked');
    expect(err.message).toContain('403');
    expect(err.message.toLowerCase()).toContain('does not bypass');
  });
});
