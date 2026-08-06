/**
 * Litmus shared testing contracts.
 *
 * This file is the single source of truth for the shapes that flow through the
 * system: what the Playwright runner collects, what each engine emits, the
 * transparent scoring model, and the persisted/shareable `TestReport`.
 *
 * The `TestReport`, `CategoryScore`, and `CheckResult` shapes below match
 * Document 05 of the spec exactly — they are persisted to Postgres (`runs`) and
 * snapshotted into shared reports, so treat them as a stable wire format.
 */

// ─────────────────────────────────────────────────────────────────────────────
// Result contract (persisted + shared)
// ─────────────────────────────────────────────────────────────────────────────

/** The three test engines. */
export type Category = 'performance' | 'accessibility' | 'seo';

/** Outcome of a single check. `warn` is a soft fail that still costs points. */
export type CheckStatus = 'pass' | 'fail' | 'warn';

/** How much a failing check matters, used for sorting + badge colour. */
export type Severity = 'info' | 'warning' | 'error';

/** A single explained check result. */
export interface CheckResult {
  /** Stable id, namespaced by category, e.g. `a11y/img-alt`. */
  id: string;
  category: Category;
  status: CheckStatus;
  severity: Severity;
  /** Human-readable title, e.g. "Images have alternative text". */
  title: string;
  /** Plain-English explanation of why this matters. */
  explanation: string;
  /** Selector / element / metric / line evidence backing the result. */
  evidence?: string;
  /** The measured value, e.g. "4.2 s" or "12 images". */
  measuredValue?: string;
  /** The threshold compared against, e.g. "< 2.5 s". */
  threshold?: string;
  /** External reference, e.g. a WCAG success-criterion id or a web.dev link. */
  reference?: string;
  /**
   * Set ONLY for dynamic (rendering/interaction) failures that have a real
   * on-screen moment in the session video. Static facts about the HTML (a
   * missing meta tag, a missing alt attribute) deliberately leave this unset.
   */
  videoTimestampMs?: number;
}

/** One contributing check's weighted effect on a category score. */
export interface ScoreContribution {
  checkId: string;
  /** Relative weight of this check within its category (engine-defined). */
  weight: number;
  passed: boolean;
  /** Points this check contributed to the 0–100 score (0 when failed). */
  contribution: number;
}

/** A transparent 0–100 score for one category, with its contributions shown. */
export interface CategoryScore {
  category: Category;
  /** 0–100, rounded. */
  score: number;
  contributions: ScoreContribution[];
}

/** Status/health band derived from a 0–100 score. */
export type ScoreBand = 'good' | 'needs-work' | 'poor';

/** Emulation profile for a run: a real desktop viewport, or a throttled phone. */
export type RunDevice = 'desktop' | 'mobile';

/** Metadata about the run that produced a report. */
export interface ReportMeta {
  /** The URL actually landed on after redirects. */
  finalUrl: string;
  /** HTTP status of the main document response. */
  statusCode: number;
  /** Total wall-clock duration of the run, in milliseconds. */
  durationMs: number;
  /** Which device profile the run emulated. */
  device: RunDevice;
}

/** The full, explained, persisted/shareable report for one run. */
export interface TestReport {
  url: string;
  /** Epoch ms — runs are timestamped because live sites are non-deterministic. */
  testedAt: number;
  scores: CategoryScore[];
  checks: CheckResult[];
  /** Session recording reference (nullable; may be failure-only). */
  videoUrl?: string;
  meta: ReportMeta;
}

// ─────────────────────────────────────────────────────────────────────────────
// Runner collection types (raw data handed from Playwright to the engines)
// ─────────────────────────────────────────────────────────────────────────────

/** Raw Core Web Vitals + load metrics gathered from the real browser load. */
export interface PerformanceMetrics {
  /** Time to First Byte (ms). */
  ttfb: number;
  /** First Contentful Paint (ms). */
  fcp: number;
  /** Largest Contentful Paint (ms). */
  lcp: number;
  /** Cumulative Layout Shift (unitless score). */
  cls: number;
  /**
   * Interaction proxy. True INP needs real user interactions; for an automated
   * load we report Total Blocking Time (ms) as the responsiveness proxy and say
   * so honestly in the UI.
   */
  tbt: number;
  /** DOMContentLoaded relative to navigation start (ms). */
  domContentLoaded: number;
  /** Load event relative to navigation start (ms). */
  load: number;
  /** Total transferred bytes across all requests. */
  totalBytes: number;
  /** Number of network requests observed. */
  requestCount: number;
  /** Count of render-blocking resources (sync CSS/JS in <head>). */
  renderBlockingCount: number;
  /** Evidence list of render-blocking resource URLs (capped). */
  renderBlockingResources: string[];
}

/** A single observed network request (trimmed for serialisation). */
export interface NetworkRequestInfo {
  url: string;
  resourceType: string;
  status: number;
  /** Transferred size in bytes (0 when served from cache / unknown). */
  bytes: number;
  /** Whether it was a render-blocking resource in the document <head>. */
  renderBlocking: boolean;
}

/** A captured browser console message. */
export interface ConsoleMessageInfo {
  type: 'log' | 'info' | 'warning' | 'error' | 'debug' | 'other';
  text: string;
  /** Epoch ms when captured (used to align with the video timeline). */
  timestampMs: number;
}

/** An uncaught page error (JS crash) captured during the run. */
export interface PageErrorInfo {
  message: string;
  timestampMs: number;
}

/** One image element's accessibility-relevant attributes. */
export interface ImageInfo {
  selector: string;
  src: string;
  hasAlt: boolean;
  altText: string | null;
  /** Decorative if role="presentation"/none or alt="" intentionally. */
  isDecorative: boolean;
  width: number;
  height: number;
}

/** A heading element with its level + text. */
export interface HeadingInfo {
  level: number;
  text: string;
  selector: string;
}

/** A form control's labelling state. */
export interface FormFieldInfo {
  selector: string;
  type: string;
  hasLabel: boolean;
  hasAccessibleName: boolean;
  name: string | null;
}

/** A computed colour-contrast sample for a run of text. */
export interface ContrastSample {
  selector: string;
  /** Sample of the text content (truncated). */
  text: string;
  foreground: string;
  background: string;
  /** Contrast ratio, 1–21. */
  ratio: number;
  fontSizePx: number;
  bold: boolean;
  /** Whether the text qualifies as "large" per WCAG (≥24px or ≥18.66px bold). */
  isLargeText: boolean;
}

/** An ARIA usage problem detected in the DOM. */
export interface AriaIssue {
  selector: string;
  /** e.g. "invalid-role", "broken-aria-reference", "aria-hidden-focusable". */
  kind: string;
  detail: string;
}

/** A hyperlink discovered on the page (for broken-link checks). */
export interface LinkInfo {
  href: string;
  /** Resolved absolute URL. */
  resolved: string;
  text: string;
  /** Same-origin internal link vs external. */
  internal: boolean;
}

/** An interactive element measured for touch-target sizing (mobile a11y). */
export interface TapTargetInfo {
  selector: string;
  /** Rendered width in CSS pixels. */
  width: number;
  /** Rendered height in CSS pixels. */
  height: number;
  /** Short label/text for evidence. */
  text: string;
}

/** A link/button with no accessible name (no text, aria-label/-labelledby, title, or img alt). */
export interface UnnamedInteractiveInfo {
  selector: string;
  /** Lower-cased tag name, e.g. "a" or "button". */
  tag: string;
}

/** Accessibility-relevant DOM data collected in the page context. */
export interface AccessibilityData {
  lang: string | null;
  hasMainLandmark: boolean;
  images: ImageInfo[];
  headings: HeadingInfo[];
  formFields: FormFieldInfo[];
  contrastSamples: ContrastSample[];
  ariaIssues: AriaIssue[];
  /** Number of elements with a positive tabindex (anti-pattern). */
  positiveTabindexCount: number;
  /** Whether a visible skip-link to main content is present. */
  hasSkipLink: boolean;
  /** Document title (also used by SEO). */
  documentTitle: string;
  /** Interactive elements smaller than the recommended touch-target size. */
  smallTapTargets: TapTargetInfo[];
  /** Total interactive elements measured for tap-target sizing. */
  tapTargetCount: number;
  /** Links/buttons with no accessible name at all (capped). */
  unnamedInteractive: UnnamedInteractiveInfo[];
  /** Total link/button-role elements checked for an accessible name. */
  namedInteractiveCount: number;
}

/** A parsed structured-data (JSON-LD) block. */
export interface StructuredDataInfo {
  /** @type value(s) found. */
  types: string[];
  valid: boolean;
  raw: string;
}

/** SEO/best-practice DOM + head data collected from the rendered page. */
export interface SeoData {
  title: string | null;
  titleLength: number;
  metaDescription: string | null;
  metaDescriptionLength: number;
  canonical: string | null;
  hasViewportMeta: boolean;
  viewportContent: string | null;
  robotsMeta: string | null;
  h1Count: number;
  headings: HeadingInfo[];
  structuredData: StructuredDataInfo[];
  ogTitle: string | null;
  ogImage: string | null;
  links: LinkInfo[];
  /** Whether the final URL was served over HTTPS. */
  isHttps: boolean;
  /** Lower-cased response header map for the main document. */
  responseHeaders: Record<string, string>;
  /** PWA: a <link rel="manifest"> is present. */
  hasManifest: boolean;
  /** PWA: the manifest href, if any. */
  manifestHref: string | null;
  /** PWA: a <meta name="theme-color"> value, if any. */
  themeColor: string | null;
  /** PWA: a service worker is registered for the page. */
  hasServiceWorker: boolean;
}

/** A timestamped step in the run, aligned to the video timeline. */
export interface TimelineStep {
  id: string;
  label: string;
  /** Milliseconds from the start of the video recording. */
  timestampMs: number;
  /** Path to a screenshot captured at this step, if any. */
  screenshotPath?: string;
}

/** A layout-shift occurrence with the moment it happened (for video deep-link). */
export interface LayoutShiftEvent {
  /** Milliseconds from recording start. */
  timestampMs: number;
  value: number;
}

/**
 * Everything the runner collects from one Playwright session, handed to the
 * engines. Paths are local filesystem paths to artifacts (video/screenshots)
 * that storage later uploads and replaces with URLs.
 */
export interface RunnerArtifacts {
  requestedUrl: string;
  /** Local temp directory holding this run's artifacts (video, screenshots). */
  runDir: string;
  /** Device profile this run emulated. */
  device: RunDevice;
  finalUrl: string;
  statusCode: number;
  isHttps: boolean;
  /** Total run wall-clock duration (ms). */
  durationMs: number;
  /** When the session started (epoch ms). */
  startedAt: number;
  /** Recording start offset (epoch ms) used to convert timestamps→video time. */
  recordingStartedAt: number;
  viewport: { width: number; height: number };
  html: string;
  performance: PerformanceMetrics;
  network: NetworkRequestInfo[];
  console: ConsoleMessageInfo[];
  pageErrors: PageErrorInfo[];
  layoutShifts: LayoutShiftEvent[];
  accessibility: AccessibilityData;
  seo: SeoData;
  timeline: TimelineStep[];
  /** Local path to the recorded session video (webm), if recording succeeded. */
  videoPath: string | null;
}

// ─────────────────────────────────────────────────────────────────────────────
// Engine + orchestration types
// ─────────────────────────────────────────────────────────────────────────────

/** What one engine returns: its checks and a transparent category score. */
export interface EngineResult {
  category: Category;
  checks: CheckResult[];
  score: CategoryScore;
}

/** A single engine's weighted check definition (used by `score.ts`). */
export interface WeightedCheck {
  check: CheckResult;
  /** Relative weight within the category. */
  weight: number;
}

/** Per-engine run status for streaming progress to the UI. */
export type EngineStatus = 'queued' | 'running' | 'done' | 'failed';

/** A progress update streamed during a run. */
export interface ProgressEvent {
  type: 'progress';
  engine: Category | 'runner';
  status: EngineStatus;
  /** Optional human-readable detail, e.g. "loading page". */
  detail?: string;
}

/** Terminal event carrying the finished report. */
export interface ReportEvent {
  type: 'report';
  report: TestReport;
}

/** Terminal event carrying an honest, sanitized failure. */
export interface RunErrorEvent {
  type: 'error';
  /** Machine code, e.g. "unreachable", "blocked", "timeout", "invalid-url". */
  code: RunErrorCode;
  /** User-facing message (already sanitized). */
  message: string;
}

/** Events emitted by the orchestrator as a run proceeds. */
export type RunEvent = ProgressEvent | ReportEvent | RunErrorEvent;

/** Categorised, honest failure reasons for a run. */
export type RunErrorCode =
  | 'invalid-url'
  | 'unreachable'
  | 'blocked'
  | 'timeout'
  | 'navigation-failed'
  | 'browser-launch-failed'
  | 'internal';

/** A live preview frame streamed from the headless browser during a run. */
export interface PreviewFrame {
  /** Base64-encoded JPEG (no data: prefix). */
  data: string;
  /** Milliseconds from recording start. */
  timestampMs: number;
}

/** Options accepted by the orchestrator / runner. */
export interface RunOptions {
  /** Device profile to emulate. Default 'desktop'. */
  device?: RunDevice;
  /** Navigation timeout in ms (default from env). */
  navTimeoutMs?: number;
  /** Max session-video length in ms (cost control). */
  maxVideoMs?: number;
  /** Whether to record video. Default true. */
  recordVideo?: boolean;
  /** Directory for temporary run artifacts. */
  tmpDir?: string;
  /** Optional callback for streaming real progress to the UI. */
  onProgress?: (event: ProgressEvent) => void;
  /** Optional callback for live preview frames (CDP screencast). */
  onFrame?: (frame: PreviewFrame) => void;
}
