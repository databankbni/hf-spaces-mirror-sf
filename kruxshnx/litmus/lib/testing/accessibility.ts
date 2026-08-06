import type {
  AccessibilityData,
  CheckResult,
  CheckStatus,
  EngineResult,
  RunDevice,
  WeightedCheck,
} from './types';
import { buildEngineResult, severityForStatus } from './score';
import { truncate } from '@/lib/utils';

/** WCAG success-criterion reference URLs. */
const WCAG = {
  '1.1.1': 'WCAG 2.1 SC 1.1.1 Non-text Content (A)',
  '1.3.1': 'WCAG 2.1 SC 1.3.1 Info and Relationships (A)',
  '1.4.3': 'WCAG 2.1 SC 1.4.3 Contrast (Minimum) (AA)',
  '2.4.1': 'WCAG 2.1 SC 2.4.1 Bypass Blocks (A)',
  '2.4.2': 'WCAG 2.1 SC 2.4.2 Page Titled (A)',
  '2.4.3': 'WCAG 2.1 SC 2.4.3 Focus Order (A)',
  '2.5.5': 'WCAG 2.1 SC 2.5.5 Target Size (Enhanced) (AAA)',
  '3.1.1': 'WCAG 2.1 SC 3.1.1 Language of Page (A)',
  '4.1.2': 'WCAG 2.1 SC 4.1.2 Name, Role, Value (A)',
} as const;

/** Minimum AA contrast ratios. */
const CONTRAST_NORMAL = 4.5;
const CONTRAST_LARGE = 3;

/**
 * Evaluate accessibility data collected from the rendered DOM into explained,
 * WCAG-referenced checks + a transparent score. These are static facts about the
 * HTML, so they cite the element/evidence rather than a video moment.
 */
export function evaluateAccessibility(
  a11y: AccessibilityData,
  device: RunDevice = 'desktop',
): EngineResult {
  const weighted: WeightedCheck[] = [];
  const add = (weight: number, check: CheckResult): void => {
    weighted.push({ check, weight });
  };

  // ── Images have alternative text (1.1.1) ─────────────────────────────────
  {
    const missing = a11y.images.filter((img) => !img.isDecorative && !img.hasAlt);
    const status: CheckStatus = missing.length === 0 ? 'pass' : 'fail';
    const first = missing[0];
    add(2, {
      id: 'a11y/img-alt',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Images have alternative text',
      explanation:
        'Screen-reader users rely on alt text to understand images. Informative images need descriptive alt; decorative ones need an empty alt="" or role="presentation".',
      measuredValue: `${missing.length} missing / ${a11y.images.length} images`,
      threshold: '0 missing',
      evidence: first ? `${first.selector} — src: ${truncate(first.src, 60)}` : undefined,
      reference: WCAG['1.1.1'],
    });
  }

  // ── Colour contrast (1.4.3) ──────────────────────────────────────────────
  {
    const failing = a11y.contrastSamples
      .filter((s) => s.ratio < (s.isLargeText ? CONTRAST_LARGE : CONTRAST_NORMAL))
      .sort((a, b) => a.ratio - b.ratio);
    let status: CheckStatus;
    if (failing.length === 0) status = 'pass';
    else if (failing.length <= 2) status = 'warn';
    else status = 'fail';
    const worst = failing[0];
    add(3, {
      id: 'a11y/contrast',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Text has sufficient colour contrast',
      explanation:
        'Low-contrast text is hard to read, especially for low-vision users. Normal text needs a contrast ratio of at least 4.5:1, large text at least 3:1. (Contrast is computed from the rendered colours and is approximate for layered/transparent backgrounds.)',
      measuredValue: `${failing.length} low-contrast / ${a11y.contrastSamples.length} sampled`,
      threshold: '≥ 4.5:1 (normal), ≥ 3:1 (large)',
      evidence: worst
        ? `${worst.selector} — ${worst.ratio}:1 (${worst.foreground} on ${worst.background}) "${truncate(worst.text, 40)}"`
        : undefined,
      reference: WCAG['1.4.3'],
    });
  }

  // ── Heading order (1.3.1) ────────────────────────────────────────────────
  {
    const levels = a11y.headings.map((h) => h.level);
    let issue: string | undefined;
    let status: CheckStatus = 'pass';
    if (levels.length === 0) {
      status = 'warn';
      issue = 'No headings found on the page.';
    } else {
      const firstLevel = levels[0];
      if (firstLevel !== undefined && firstLevel !== 1) {
        status = 'warn';
        issue = `First heading is h${firstLevel}, expected an h1.`;
      }
      for (let i = 1; i < levels.length; i += 1) {
        const prev = levels[i - 1];
        const curr = levels[i];
        if (prev !== undefined && curr !== undefined && curr - prev > 1) {
          status = 'warn';
          const node = a11y.headings[i];
          issue = `Heading level jumps from h${prev} to h${curr}${node ? ` (${node.selector})` : ''}.`;
          break;
        }
      }
    }
    add(1.5, {
      id: 'a11y/heading-order',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Headings are in a logical order',
      explanation:
        'Headings convey document structure to assistive tech. Levels should not skip (e.g. h2 → h4), and the page should start at h1.',
      measuredValue: `${a11y.headings.length} headings`,
      threshold: 'No skipped levels',
      evidence: issue,
      reference: WCAG['1.3.1'],
    });
  }

  // ── Form fields have labels (1.3.1 / 4.1.2) ──────────────────────────────
  {
    const unlabeled = a11y.formFields.filter((f) => !f.hasAccessibleName);
    const status: CheckStatus = unlabeled.length === 0 ? 'pass' : 'fail';
    const first = unlabeled[0];
    add(2, {
      id: 'a11y/form-labels',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Form fields have accessible labels',
      explanation:
        'Every input needs a programmatic label (a <label>, aria-label, or aria-labelledby) so assistive tech can announce its purpose. A placeholder is not a label.',
      measuredValue: `${unlabeled.length} unlabeled / ${a11y.formFields.length} fields`,
      threshold: '0 unlabeled',
      evidence: first ? `${first.selector} (type: ${first.type})` : undefined,
      reference: WCAG['4.1.2'],
    });
  }

  // ── Links & buttons have accessible names (4.1.2) ────────────────────────
  {
    const unnamed = a11y.unnamedInteractive;
    let status: CheckStatus;
    if (a11y.namedInteractiveCount === 0 || unnamed.length === 0) status = 'pass';
    else if (unnamed.length <= 2) status = 'warn';
    else status = 'fail';
    const first = unnamed[0];
    add(2, {
      id: 'a11y/link-button-name',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Links and buttons have accessible names',
      explanation:
        'Every link and button needs a name a screen reader can announce — visible text, an aria-label, or a descriptive alt on an inner icon/image. An icon-only button or image link with none of these is silent to assistive tech.',
      measuredValue: `${unnamed.length} unnamed / ${a11y.namedInteractiveCount} checked`,
      threshold: '0 unnamed',
      evidence: first ? `${first.tag} — ${first.selector}` : undefined,
      reference: WCAG['4.1.2'],
    });
  }

  // ── Document language (3.1.1) ────────────────────────────────────────────
  {
    const hasLang = Boolean(a11y.lang && a11y.lang.trim());
    const status: CheckStatus = hasLang ? 'pass' : 'fail';
    add(1, {
      id: 'a11y/document-lang',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Page has a language declared',
      explanation:
        'A <html lang="…"> attribute tells screen readers which language to pronounce, and helps browsers offer translation.',
      measuredValue: hasLang ? `lang="${a11y.lang}"` : 'missing',
      threshold: 'present',
      reference: WCAG['3.1.1'],
    });
  }

  // ── Valid ARIA usage (4.1.2) ─────────────────────────────────────────────
  {
    let status: CheckStatus;
    if (a11y.ariaIssues.length === 0) status = 'pass';
    else if (a11y.ariaIssues.length <= 2) status = 'warn';
    else status = 'fail';
    const first = a11y.ariaIssues[0];
    add(1.5, {
      id: 'a11y/aria-valid',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'ARIA is used correctly',
      explanation:
        'Invalid roles, broken aria-labelledby/describedby references, or focusable content inside aria-hidden break assistive technology rather than help it.',
      measuredValue: `${a11y.ariaIssues.length} issue(s)`,
      threshold: '0 issues',
      evidence: first ? `${first.selector} — ${first.detail}` : undefined,
      reference: WCAG['4.1.2'],
    });
  }

  // ── Main landmark (1.3.1, best practice) ─────────────────────────────────
  {
    const status: CheckStatus = a11y.hasMainLandmark ? 'pass' : 'warn';
    add(1, {
      id: 'a11y/landmark-main',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Page has a main landmark',
      explanation:
        'A <main> (or role="main") landmark lets screen-reader users jump straight to the primary content, skipping repeated navigation.',
      measuredValue: a11y.hasMainLandmark ? 'present' : 'missing',
      threshold: 'present',
      reference: WCAG['1.3.1'],
    });
  }

  // ── No positive tabindex (2.4.3) ─────────────────────────────────────────
  {
    const status: CheckStatus = a11y.positiveTabindexCount === 0 ? 'pass' : 'warn';
    add(0.5, {
      id: 'a11y/tabindex',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'No positive tabindex values',
      explanation:
        'tabindex greater than 0 forces an unnatural keyboard order that is hard to predict and maintain. Prefer DOM order with tabindex="0" or none.',
      measuredValue: `${a11y.positiveTabindexCount} element(s)`,
      threshold: '0',
      reference: WCAG['2.4.3'],
    });
  }

  // ── Page title (2.4.2) ───────────────────────────────────────────────────
  {
    const hasTitle = Boolean(a11y.documentTitle && a11y.documentTitle.trim());
    const status: CheckStatus = hasTitle ? 'pass' : 'fail';
    add(1, {
      id: 'a11y/page-title',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Page has a descriptive title',
      explanation:
        'The <title> is the first thing a screen reader announces and labels the browser tab. Every page needs a unique, descriptive title.',
      measuredValue: hasTitle ? truncate(a11y.documentTitle, 50) : 'missing',
      threshold: 'present',
      reference: WCAG['2.4.2'],
    });
  }

  // ── Touch-target size (mobile; informational on desktop) ─────────────────
  {
    const small = a11y.smallTapTargets;
    let status: CheckStatus;
    if (a11y.tapTargetCount === 0 || small.length === 0) status = 'pass';
    else if (small.length <= 3) status = 'warn';
    else status = 'fail';
    const first = small[0];
    // On desktop this is informational (weight 0); on touch devices it counts.
    add(device === 'mobile' ? 1.5 : 0, {
      id: 'a11y/tap-targets',
      category: 'accessibility',
      status,
      severity: severityForStatus(status),
      title: 'Touch targets are large enough',
      explanation:
        'On touch screens, buttons and links should be at least 44×44 CSS pixels so they are easy to tap accurately. This matters most on mobile.',
      measuredValue: `${small.length} small / ${a11y.tapTargetCount} interactive`,
      threshold: '≥ 44×44 px',
      evidence: first
        ? `${first.selector} — ${first.width}×${first.height}px${first.text ? ` "${truncate(first.text, 30)}"` : ''}`
        : undefined,
      reference: WCAG['2.5.5'],
    });
  }

  return buildEngineResult('accessibility', weighted);
}
