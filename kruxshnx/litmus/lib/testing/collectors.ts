import type { AccessibilityData, SeoData } from './types';

/*
 * These functions run INSIDE the page (via Playwright's addInitScript /
 * page.evaluate). They must be fully self-contained — no module-scope imports
 * or closures — because Playwright serialises the function body into the
 * browser. Type-only imports are erased at compile time and are safe.
 *
 * They reference browser globals (window, document, performance,
 * PerformanceObserver) which exist via the TS "dom" lib.
 */

interface LitmusPerfBucket {
  lcp: number;
  fcp: number;
  cls: number;
  layoutShifts: { startTime: number; value: number }[];
  longTasks: { startTime: number; duration: number }[];
}

declare global {
  interface Window {
    __litmusPerf?: LitmusPerfBucket;
  }
}

/** Result of reading the in-page performance bucket + navigation timing. */
export interface PerfReadResult {
  /** performance.timeOrigin — epoch ms of navigation start (alignment anchor). */
  timeOrigin: number;
  ttfb: number;
  fcp: number;
  lcp: number;
  cls: number;
  tbt: number;
  domContentLoaded: number;
  load: number;
  /** Layout-shift events with page-relative startTime (ms) and CLS value. */
  layoutShifts: { startTime: number; value: number }[];
}

/** DOM data collected after load, minus the server-derived SEO fields. */
export interface DomCollection {
  accessibility: AccessibilityData;
  seo: Omit<SeoData, 'isHttps' | 'responseHeaders' | 'hasServiceWorker'>;
  renderBlockingResources: string[];
}

/**
 * Installed via `context.addInitScript` BEFORE navigation so the observers catch
 * early paint/LCP/layout-shift/long-task entries. Buffers them on `window`.
 */
export function installPerfObservers(): void {
  const bucket: LitmusPerfBucket = {
    lcp: 0,
    fcp: 0,
    cls: 0,
    layoutShifts: [],
    longTasks: [],
  };
  window.__litmusPerf = bucket;

  const observe = (type: string, handle: (entries: PerformanceEntryList) => void): void => {
    try {
      const po = new PerformanceObserver((list) => handle(list.getEntries()));
      po.observe({ type, buffered: true });
    } catch {
      /* entry type unsupported in this browser — ignore */
    }
  };

  observe('largest-contentful-paint', (entries) => {
    for (const entry of entries) bucket.lcp = entry.startTime;
  });

  observe('paint', (entries) => {
    for (const entry of entries) {
      if (entry.name === 'first-contentful-paint') bucket.fcp = entry.startTime;
    }
  });

  observe('layout-shift', (entries) => {
    for (const entry of entries) {
      const shift = entry as unknown as {
        value: number;
        hadRecentInput: boolean;
        startTime: number;
      };
      if (!shift.hadRecentInput) {
        bucket.cls += shift.value;
        bucket.layoutShifts.push({ startTime: shift.startTime, value: shift.value });
      }
    }
  });

  observe('longtask', (entries) => {
    for (const entry of entries) {
      bucket.longTasks.push({ startTime: entry.startTime, duration: entry.duration });
    }
  });
}

/** Read the buffered performance data + navigation timing after the page settles. */
export function readPerf(): PerfReadResult {
  const navEntries = performance.getEntriesByType('navigation');
  const nav = navEntries.length > 0 ? (navEntries[0] as PerformanceNavigationTiming) : undefined;
  const bucket = window.__litmusPerf;

  const paints = performance.getEntriesByType('paint');
  const fcpEntry = paints.find((p) => p.name === 'first-contentful-paint');
  const fcp = bucket && bucket.fcp > 0 ? bucket.fcp : fcpEntry ? fcpEntry.startTime : 0;
  const lcp = bucket ? bucket.lcp : 0;
  const cls = bucket ? bucket.cls : 0;
  const layoutShifts = bucket ? bucket.layoutShifts.slice() : [];
  const load = nav ? nav.loadEventEnd : 0;

  // Total Blocking Time: sum of (longtask - 50ms) for tasks between FCP and load.
  let tbt = 0;
  if (bucket) {
    for (const task of bucket.longTasks) {
      if (task.startTime + task.duration < fcp) continue;
      if (load > 0 && task.startTime > load) continue;
      tbt += Math.max(0, task.duration - 50);
    }
  }

  return {
    timeOrigin: performance.timeOrigin,
    ttfb: nav ? nav.responseStart : 0,
    fcp,
    lcp,
    cls,
    tbt,
    domContentLoaded: nav ? nav.domContentLoadedEventEnd : 0,
    load,
    layoutShifts,
  };
}

/**
 * Collect accessibility + SEO data from the rendered DOM. Fully self-contained:
 * all helpers are nested so the function serialises cleanly into the page.
 */
export function collectPageData(): DomCollection {
  // ── helpers ────────────────────────────────────────────────────────────────
  const cssEscape = (value: string): string => {
    if (typeof window.CSS !== 'undefined' && typeof window.CSS.escape === 'function') {
      return window.CSS.escape(value);
    }
    return value.replace(/["\\\]#.:>~+*\s]/g, '\\$&');
  };

  const cssPath = (el: Element): string => {
    if (el.id) return `#${cssEscape(el.id)}`;
    const parts: string[] = [];
    let node: Element | null = el;
    let depth = 0;
    while (node && node.nodeType === 1 && depth < 4) {
      if (node.id) {
        parts.unshift(`#${cssEscape(node.id)}`);
        break;
      }
      let selector = node.nodeName.toLowerCase();
      const parent: Element | null = node.parentElement;
      if (parent) {
        const current = node;
        const sameTag = Array.from(parent.children).filter((c) => c.nodeName === current.nodeName);
        if (sameTag.length > 1) {
          selector += `:nth-of-type(${sameTag.indexOf(current) + 1})`;
        }
      }
      parts.unshift(selector);
      node = node.parentElement;
      depth += 1;
    }
    return parts.join(' > ');
  };

  const directText = (el: Element): string => {
    let text = '';
    for (const child of Array.from(el.childNodes)) {
      if (child.nodeType === 3) text += child.textContent ?? '';
    }
    return text.trim();
  };

  const parseColor = (input: string): { r: number; g: number; b: number; a: number } | null => {
    if (!input || input === 'transparent') return { r: 0, g: 0, b: 0, a: 0 };
    const match = input.match(/rgba?\(([^)]+)\)/);
    if (!match || !match[1]) return null;
    const parts = match[1].split(',').map((s) => parseFloat(s.trim()));
    const r = parts[0] ?? 0;
    const g = parts[1] ?? 0;
    const b = parts[2] ?? 0;
    const a = parts.length >= 4 ? (parts[3] ?? 1) : 1;
    if ([r, g, b].some((n) => Number.isNaN(n))) return null;
    return { r, g, b, a };
  };

  const toHex = (c: { r: number; g: number; b: number }): string => {
    const h = (n: number) =>
      Math.max(0, Math.min(255, Math.round(n)))
        .toString(16)
        .padStart(2, '0');
    return `#${h(c.r)}${h(c.g)}${h(c.b)}`;
  };

  const luminance = (r: number, g: number, b: number): number => {
    const channel = (v: number): number => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
  };

  const contrastRatio = (l1: number, l2: number): number => {
    const lighter = Math.max(l1, l2);
    const darker = Math.min(l1, l2);
    return (lighter + 0.05) / (darker + 0.05);
  };

  const effectiveBg = (el: Element): { r: number; g: number; b: number } => {
    const chain: { r: number; g: number; b: number; a: number }[] = [];
    let node: Element | null = el;
    while (node) {
      const color = parseColor(getComputedStyle(node).backgroundColor);
      if (color && color.a > 0) chain.push(color);
      node = node.parentElement;
    }
    let base = { r: 255, g: 255, b: 255 };
    for (let i = chain.length - 1; i >= 0; i -= 1) {
      const c = chain[i];
      if (!c) continue;
      base = {
        r: c.r * c.a + base.r * (1 - c.a),
        g: c.g * c.a + base.g * (1 - c.a),
        b: c.b * c.a + base.b * (1 - c.a),
      };
    }
    return { r: Math.round(base.r), g: Math.round(base.g), b: Math.round(base.b) };
  };

  // ── accessibility: images ────────────────────────────────────────────────
  const images = Array.from(document.querySelectorAll('img'))
    .slice(0, 300)
    .map((img) => {
      const altAttr = img.getAttribute('alt');
      const role = (img.getAttribute('role') ?? '').toLowerCase();
      return {
        selector: cssPath(img),
        src: img.currentSrc || img.src || img.getAttribute('src') || '',
        hasAlt: altAttr !== null,
        altText: altAttr,
        isDecorative: role === 'presentation' || role === 'none' || altAttr === '',
        width: img.naturalWidth || img.width || 0,
        height: img.naturalHeight || img.height || 0,
      };
    });

  // ── accessibility: headings ──────────────────────────────────────────────
  const headings = Array.from(document.querySelectorAll('h1, h2, h3, h4, h5, h6'))
    .slice(0, 200)
    .map((h) => ({
      level: parseInt(h.nodeName.substring(1), 10),
      text: (h.textContent ?? '').trim().slice(0, 120),
      selector: cssPath(h),
    }));

  // ── accessibility: form fields ───────────────────────────────────────────
  const skipTypes = new Set(['hidden', 'submit', 'button', 'reset', 'image']);
  const formFields = Array.from(document.querySelectorAll('input, select, textarea'))
    .filter((el) => !skipTypes.has((el.getAttribute('type') ?? '').toLowerCase()))
    .slice(0, 200)
    .map((el) => {
      const id = el.getAttribute('id');
      let hasLabel = false;
      if (id) {
        try {
          hasLabel = document.querySelector(`label[for="${cssEscape(id)}"]`) !== null;
        } catch {
          hasLabel = false;
        }
      }
      if (!hasLabel && el.closest('label')) hasLabel = true;
      const ariaLabel = el.getAttribute('aria-label');
      const ariaLabelledby = el.getAttribute('aria-labelledby');
      const title = el.getAttribute('title');
      const hasAccessibleName =
        hasLabel ||
        Boolean(ariaLabel && ariaLabel.trim()) ||
        Boolean(ariaLabelledby && ariaLabelledby.trim()) ||
        Boolean(title && title.trim());
      return {
        selector: cssPath(el),
        type: (el.getAttribute('type') ?? el.nodeName).toLowerCase(),
        hasLabel,
        hasAccessibleName,
        name: el.getAttribute('name'),
      };
    });

  // ── accessibility: contrast samples ──────────────────────────────────────
  const contrastSamples: AccessibilityData['contrastSamples'] = [];
  const textSelectors =
    'p, a, span, li, h1, h2, h3, h4, h5, h6, button, label, td, th, dd, dt, strong, em, small, blockquote, figcaption, summary';
  const candidates = Array.from(document.querySelectorAll(textSelectors));
  let scanned = 0;
  for (const el of candidates) {
    if (scanned >= 500 || contrastSamples.length >= 150) break;
    const text = directText(el);
    if (!text) continue;
    if ((el as HTMLElement).getClientRects().length === 0) continue;
    const style = getComputedStyle(el);
    if (
      style.visibility === 'hidden' ||
      style.display === 'none' ||
      parseFloat(style.opacity || '1') === 0
    ) {
      continue;
    }
    if (style.backgroundImage && style.backgroundImage !== 'none') continue;
    const fg = parseColor(style.color);
    if (!fg || fg.a === 0) continue;
    scanned += 1;
    const bg = effectiveBg(el);
    const ratio = contrastRatio(luminance(fg.r, fg.g, fg.b), luminance(bg.r, bg.g, bg.b));
    const fontSizePx = parseFloat(style.fontSize) || 16;
    const bold = (parseInt(style.fontWeight, 10) || 400) >= 700;
    contrastSamples.push({
      selector: cssPath(el),
      text: text.slice(0, 60),
      foreground: toHex(fg),
      background: toHex(bg),
      ratio: Math.round(ratio * 100) / 100,
      fontSizePx: Math.round(fontSizePx * 100) / 100,
      bold,
      isLargeText: fontSizePx >= 24 || (bold && fontSizePx >= 18.66),
    });
  }

  // ── accessibility: ARIA issues ───────────────────────────────────────────
  const ariaIssues: AccessibilityData['ariaIssues'] = [];
  const knownRoles = new Set([
    'alert',
    'alertdialog',
    'application',
    'article',
    'banner',
    'button',
    'cell',
    'checkbox',
    'columnheader',
    'combobox',
    'complementary',
    'contentinfo',
    'definition',
    'dialog',
    'directory',
    'document',
    'feed',
    'figure',
    'form',
    'grid',
    'gridcell',
    'group',
    'heading',
    'img',
    'link',
    'list',
    'listbox',
    'listitem',
    'log',
    'main',
    'marquee',
    'math',
    'menu',
    'menubar',
    'menuitem',
    'menuitemcheckbox',
    'menuitemradio',
    'navigation',
    'none',
    'note',
    'option',
    'presentation',
    'progressbar',
    'radio',
    'radiogroup',
    'region',
    'row',
    'rowgroup',
    'rowheader',
    'scrollbar',
    'search',
    'searchbox',
    'separator',
    'slider',
    'spinbutton',
    'status',
    'switch',
    'tab',
    'table',
    'tablist',
    'tabpanel',
    'term',
    'textbox',
    'timer',
    'toolbar',
    'tooltip',
    'tree',
    'treegrid',
    'treeitem',
  ]);
  for (const el of Array.from(document.querySelectorAll('[role]')).slice(0, 300)) {
    if (ariaIssues.length >= 50) break;
    const roles = (el.getAttribute('role') ?? '').split(/\s+/).filter(Boolean);
    const invalid = roles.find((r) => !knownRoles.has(r.toLowerCase()));
    if (invalid) {
      ariaIssues.push({
        selector: cssPath(el),
        kind: 'invalid-role',
        detail: `Unknown ARIA role "${invalid}"`,
      });
    }
  }
  for (const el of Array.from(
    document.querySelectorAll('[aria-labelledby], [aria-describedby]'),
  ).slice(0, 300)) {
    if (ariaIssues.length >= 50) break;
    for (const attr of ['aria-labelledby', 'aria-describedby']) {
      const value = el.getAttribute(attr);
      if (!value) continue;
      const missing = value
        .split(/\s+/)
        .filter(Boolean)
        .filter((id) => !document.getElementById(id));
      if (missing.length > 0) {
        ariaIssues.push({
          selector: cssPath(el),
          kind: 'broken-aria-reference',
          detail: `${attr} references missing id(s): ${missing.join(', ')}`,
        });
      }
    }
  }
  for (const el of Array.from(document.querySelectorAll('[aria-hidden="true"]')).slice(0, 300)) {
    if (ariaIssues.length >= 50) break;
    if (el.querySelector('a[href], button, input, select, textarea, [tabindex]')) {
      ariaIssues.push({
        selector: cssPath(el),
        kind: 'aria-hidden-focusable',
        detail: 'An aria-hidden element contains focusable content (hidden from AT but tabbable).',
      });
    }
  }

  // ── accessibility: tap targets (mobile touch sizing) ─────────────────────
  const MIN_TAP_PX = 44;
  const smallTapTargets: AccessibilityData['smallTapTargets'] = [];
  let tapTargetCount = 0;
  const interactiveSelector =
    'a[href], button, input:not([type="hidden"]), select, textarea, [role="button"], [role="link"], [role="checkbox"], [role="radio"], [role="switch"], [role="tab"]';
  for (const el of Array.from(document.querySelectorAll(interactiveSelector)).slice(0, 600)) {
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') continue;
    // Inline links inside prose are exempt from touch-target sizing.
    if (el.nodeName === 'A' && style.display === 'inline') continue;
    const rect = (el as HTMLElement).getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    tapTargetCount += 1;
    if (rect.width < MIN_TAP_PX || rect.height < MIN_TAP_PX) {
      if (smallTapTargets.length < 50) {
        const label =
          (el.textContent ?? '').trim() ||
          el.getAttribute('aria-label') ||
          el.getAttribute('name') ||
          '';
        smallTapTargets.push({
          selector: cssPath(el),
          width: Math.round(rect.width),
          height: Math.round(rect.height),
          text: label.slice(0, 40),
        });
      }
    }
  }

  // ── accessibility: links/buttons with no accessible name (4.1.2) ─────────
  const unnamedInteractive: AccessibilityData['unnamedInteractive'] = [];
  let namedInteractiveCount = 0;
  const nameSelector = 'a[href], button, [role="button"], [role="link"]';
  for (const el of Array.from(document.querySelectorAll(nameSelector)).slice(0, 600)) {
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') continue;
    const rect = (el as HTMLElement).getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    namedInteractiveCount += 1;
    const text = (el.textContent ?? '').trim();
    const ariaLabel = el.getAttribute('aria-label');
    const ariaLabelledby = el.getAttribute('aria-labelledby');
    const title = el.getAttribute('title');
    const hasImgAlt = Array.from(el.querySelectorAll('img')).some((img) => {
      const alt = img.getAttribute('alt');
      return Boolean(alt && alt.trim());
    });
    const hasAccessibleName =
      Boolean(text) ||
      Boolean(ariaLabel && ariaLabel.trim()) ||
      Boolean(ariaLabelledby && ariaLabelledby.trim()) ||
      Boolean(title && title.trim()) ||
      hasImgAlt;
    if (!hasAccessibleName && unnamedInteractive.length < 50) {
      unnamedInteractive.push({ selector: cssPath(el), tag: el.nodeName.toLowerCase() });
    }
  }

  // ── accessibility: misc landmarks/lang ───────────────────────────────────
  const positiveTabindexCount = Array.from(document.querySelectorAll('[tabindex]')).filter(
    (el) => (parseInt(el.getAttribute('tabindex') ?? '0', 10) || 0) > 0,
  ).length;
  const skipCandidate = document.querySelector('a[href^="#"]');
  const hasSkipLink = Boolean(
    skipCandidate && /skip|main|content/i.test(skipCandidate.textContent ?? ''),
  );

  const accessibility: AccessibilityData = {
    lang: document.documentElement.getAttribute('lang'),
    hasMainLandmark: document.querySelector('main, [role="main"]') !== null,
    images,
    headings,
    formFields,
    contrastSamples,
    ariaIssues,
    positiveTabindexCount,
    hasSkipLink,
    documentTitle: document.title,
    smallTapTargets,
    tapTargetCount,
    unnamedInteractive,
    namedInteractiveCount,
  };

  // ── SEO: head + structured data + links ──────────────────────────────────
  const metaContent = (selector: string): string | null => {
    const el = document.querySelector(selector);
    const content = el?.getAttribute('content');
    return content && content.trim() ? content.trim() : null;
  };

  const extractTypes = (node: unknown, out: string[]): void => {
    if (Array.isArray(node)) {
      for (const n of node) extractTypes(n, out);
      return;
    }
    if (node && typeof node === 'object') {
      const obj = node as Record<string, unknown>;
      const type = obj['@type'];
      if (typeof type === 'string') out.push(type);
      else if (Array.isArray(type)) for (const t of type) if (typeof t === 'string') out.push(t);
      if (Array.isArray(obj['@graph'])) extractTypes(obj['@graph'], out);
    }
  };

  const structuredData = Array.from(document.querySelectorAll('script[type="application/ld+json"]'))
    .slice(0, 20)
    .map((script) => {
      const raw = script.textContent ?? '';
      const types: string[] = [];
      let valid = true;
      try {
        extractTypes(JSON.parse(raw), types);
      } catch {
        valid = false;
      }
      return { types, valid, raw: raw.slice(0, 500) };
    });

  const origin = location.origin;
  const links = Array.from(document.querySelectorAll('a[href]'))
    .slice(0, 500)
    .map((a) => {
      const href = a.getAttribute('href') ?? '';
      let resolved = href;
      let internal = false;
      try {
        const url = new URL(href, location.href);
        resolved = url.href;
        internal = url.origin === origin;
      } catch {
        /* keep raw href */
      }
      return { href, resolved, text: (a.textContent ?? '').trim().slice(0, 80), internal };
    })
    .filter((l) => /^https?:/i.test(l.resolved));

  const renderBlockingResources: string[] = [];
  const head = document.head;
  if (head) {
    for (const s of Array.from(head.querySelectorAll('script[src]'))) {
      const script = s as HTMLScriptElement;
      if (!script.async && !script.defer && script.type !== 'module' && script.src) {
        renderBlockingResources.push(script.src);
      }
      if (renderBlockingResources.length >= 30) break;
    }
    for (const l of Array.from(head.querySelectorAll('link[rel="stylesheet"]'))) {
      const link = l as HTMLLinkElement;
      const media = link.media;
      if (link.href && (!media || media === 'all' || media === 'screen')) {
        renderBlockingResources.push(link.href);
      }
      if (renderBlockingResources.length >= 30) break;
    }
  }

  const title = document.title || null;
  const metaDescription = metaContent('meta[name="description"]');
  const viewportEl = document.querySelector('meta[name="viewport"]');
  const manifestLink = document.querySelector('link[rel="manifest"]');

  const seo: Omit<SeoData, 'isHttps' | 'responseHeaders' | 'hasServiceWorker'> = {
    title,
    titleLength: title ? title.length : 0,
    metaDescription,
    metaDescriptionLength: metaDescription ? metaDescription.length : 0,
    canonical: document.querySelector('link[rel="canonical"]')?.getAttribute('href') ?? null,
    hasViewportMeta: viewportEl !== null,
    viewportContent: viewportEl?.getAttribute('content') ?? null,
    robotsMeta: metaContent('meta[name="robots"]'),
    h1Count: document.querySelectorAll('h1').length,
    headings,
    structuredData,
    ogTitle: metaContent('meta[property="og:title"]'),
    ogImage: metaContent('meta[property="og:image"]'),
    links,
    hasManifest: manifestLink !== null,
    manifestHref: manifestLink?.getAttribute('href') ?? null,
    themeColor: metaContent('meta[name="theme-color"]'),
  };

  return { accessibility, seo, renderBlockingResources };
}
