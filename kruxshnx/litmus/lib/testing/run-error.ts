import type { RunErrorCode } from './types';

/**
 * A categorised, user-safe failure raised by the runner/orchestrator. The
 * `message` is already sanitized for display; `code` lets the UI choose an
 * honest empty/error state. Never wrap a secret or raw stack into `message`.
 */
export class RunError extends Error {
  readonly code: RunErrorCode;
  /** Optional internal detail for server logs only (never sent to clients). */
  readonly internalDetail?: string;

  constructor(code: RunErrorCode, message: string, internalDetail?: string) {
    super(message);
    this.name = 'RunError';
    this.code = code;
    this.internalDetail = internalDetail;
  }
}

/** Type guard for `RunError`. */
export function isRunError(value: unknown): value is RunError {
  return value instanceof RunError;
}

/**
 * Map a low-level navigation/browser failure to an honest `RunError`. We never
 * try to defeat blocks — we report them.
 */
export function classifyNavigationError(error: unknown, url: string): RunError {
  const raw = error instanceof Error ? error.message : String(error);
  const name = error instanceof Error ? error.name : '';

  if (name === 'TimeoutError' || /timeout/i.test(raw)) {
    return new RunError(
      'timeout',
      'This URL took too long to load and the test timed out. The site may be very slow or unresponsive.',
      raw,
    );
  }

  if (
    /ERR_NAME_NOT_RESOLVED|ERR_ADDRESS_UNREACHABLE|ERR_CONNECTION_REFUSED|ERR_CONNECTION_TIMED_OUT|ERR_CONNECTION_RESET|ERR_NETWORK_CHANGED|ERR_INTERNET_DISCONNECTED|getaddrinfo|ENOTFOUND/i.test(
      raw,
    )
  ) {
    return new RunError(
      'unreachable',
      "Couldn't reach this URL. It may be down, the address may be wrong, or it may be blocking automated access.",
      raw,
    );
  }

  if (/ERR_CERT|SSL|ERR_SSL|certificate/i.test(raw)) {
    return new RunError(
      'navigation-failed',
      'This site has an SSL/certificate problem that prevented a secure load.',
      raw,
    );
  }

  if (/ERR_ABORTED|ERR_BLOCKED|ERR_FAILED|net::/i.test(raw)) {
    return new RunError(
      'navigation-failed',
      "The browser couldn't complete loading this URL.",
      raw,
    );
  }

  return new RunError(
    'navigation-failed',
    `Couldn't load ${url}. The page may be blocking automated access.`,
    raw,
  );
}

/** Honest message for a hard HTTP block status on the main document. */
export function blockedError(status: number, url: string): RunError {
  return new RunError(
    'blocked',
    `This URL responded with HTTP ${status}, which usually means it is blocking automated access. Litmus does not bypass bot protection — try a publicly accessible page.`,
    `blocked status ${status} for ${url}`,
  );
}
