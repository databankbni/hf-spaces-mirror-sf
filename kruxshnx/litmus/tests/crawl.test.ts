import { describe, expect, it } from 'vitest';

import type { LinkInfo } from '@/lib/testing/types';
import { pickInternalPages } from '@/lib/testing/crawl';

function link(resolved: string, internal = true): LinkInfo {
  return { href: resolved, resolved, text: '', internal };
}

describe('pickInternalPages', () => {
  it('picks distinct internal pages, skipping the entry, files, externals and dupes', () => {
    const links = [
      link('https://a.com/'), // entry — excluded
      link('https://a.com/about'),
      link('https://a.com/about#team'), // same path — excluded
      link('https://a.com/about/'), // trailing slash — same path
      link('https://a.com/work'),
      link('https://a.com/cv.pdf'), // file — excluded
      link('https://other.com/x', false), // external — excluded
      link('https://a.com/contact'),
      link('https://a.com/blog'),
    ];
    expect(pickInternalPages(links, 'https://a.com/', 3)).toEqual([
      'https://a.com/about',
      'https://a.com/work',
      'https://a.com/contact',
    ]);
  });

  it('honours the limit', () => {
    const links = [link('https://a.com/p1'), link('https://a.com/p2'), link('https://a.com/p3')];
    expect(pickInternalPages(links, 'https://a.com/', 2)).toHaveLength(2);
  });

  it('returns nothing when there are no internal links', () => {
    expect(pickInternalPages([link('https://x.com/a', false)], 'https://a.com/', 5)).toEqual([]);
  });
});
