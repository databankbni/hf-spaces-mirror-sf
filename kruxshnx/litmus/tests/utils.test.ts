import { describe, expect, it } from 'vitest';

import {
  cn,
  clamp,
  formatBytes,
  formatMs,
  formatTimecode,
  genShortId,
  hostLabel,
  isValidHttpUrl,
  normalizeUrl,
  scoreBand,
  truncate,
} from '@/lib/utils';

describe('cn', () => {
  it('joins truthy class names', () => {
    expect(cn('a', 'b', 'c')).toBe('a b c');
  });

  it('drops falsy values', () => {
    expect(cn('a', false, null, undefined, 'b')).toBe('a b');
  });

  it('resolves conflicting tailwind utilities so the last one wins', () => {
    expect(cn('px-2 px-4')).toBe('px-4');
    expect(cn('text-foreground', 'text-primary')).toBe('text-primary');
  });

  it('supports conditional object syntax', () => {
    expect(cn('base', { active: true, disabled: false })).toBe('base active');
  });
});

describe('clamp', () => {
  it('bounds values to the range', () => {
    expect(clamp(5, 0, 10)).toBe(5);
    expect(clamp(-3, 0, 10)).toBe(0);
    expect(clamp(99, 0, 10)).toBe(10);
  });
});

describe('isValidHttpUrl', () => {
  it('accepts http and https', () => {
    expect(isValidHttpUrl('http://a.com')).toBe(true);
    expect(isValidHttpUrl('https://a.com/path?x=1')).toBe(true);
  });
  it('rejects other schemes and garbage', () => {
    expect(isValidHttpUrl('ftp://a.com')).toBe(false);
    expect(isValidHttpUrl('javascript:alert(1)')).toBe(false);
    expect(isValidHttpUrl('not a url')).toBe(false);
  });
});

describe('normalizeUrl', () => {
  it('adds a default https scheme', () => {
    expect(normalizeUrl('example.com')).toBe('https://example.com/');
  });
  it('preserves an explicit scheme and path', () => {
    expect(normalizeUrl('http://example.com/a')).toBe('http://example.com/a');
  });
  it('allows localhost without a dot', () => {
    expect(normalizeUrl('localhost:3000')).toBe('https://localhost:3000/');
  });
  it('rejects empty and dot-less hostnames', () => {
    expect(normalizeUrl('   ')).toBeNull();
    expect(normalizeUrl('notahost')).toBeNull();
  });
});

describe('formatBytes', () => {
  it('formats common sizes', () => {
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(1536)).toBe('1.5 KB');
    expect(formatBytes(1048576)).toBe('1 MB');
  });
});

describe('formatMs', () => {
  it('uses ms under a second and seconds above', () => {
    expect(formatMs(450)).toBe('450 ms');
    expect(formatMs(4200)).toBe('4.20 s');
    expect(formatMs(Number.NaN)).toBe('—');
  });
});

describe('formatTimecode', () => {
  it('formats m:ss', () => {
    expect(formatTimecode(9500)).toBe('0:09');
    expect(formatTimecode(75000)).toBe('1:15');
    expect(formatTimecode(-100)).toBe('0:00');
  });
});

describe('scoreBand', () => {
  it('bands on 90/50 cutoffs', () => {
    expect(scoreBand(95)).toBe('good');
    expect(scoreBand(90)).toBe('good');
    expect(scoreBand(75)).toBe('needs-work');
    expect(scoreBand(50)).toBe('needs-work');
    expect(scoreBand(33)).toBe('poor');
  });
});

describe('genShortId', () => {
  it('produces a lowercase alphanumeric id of the requested length', () => {
    const id = genShortId(10);
    expect(id).toHaveLength(10);
    expect(id).toMatch(/^[0-9a-z]+$/);
  });
  it('is practically unique across calls', () => {
    const ids = new Set(Array.from({ length: 500 }, () => genShortId(10)));
    expect(ids.size).toBe(500);
  });
});

describe('truncate', () => {
  it('leaves short text untouched and ellipsizes long text', () => {
    expect(truncate('short', 80)).toBe('short');
    expect(truncate('abcdefghij', 5)).toBe('abcd…');
  });
});

describe('hostLabel', () => {
  it('strips scheme, path and www', () => {
    expect(hostLabel('https://www.example.com/a/b')).toBe('example.com');
    expect(hostLabel('http://sub.example.org')).toBe('sub.example.org');
  });
});
