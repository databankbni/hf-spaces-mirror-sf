import { NextResponse } from 'next/server';

import type { RunErrorCode } from '@/lib/testing/types';
import { isRunError } from '@/lib/testing/run-error';

/** Shape of every error response body returned by the API. */
export interface ApiErrorBody {
  error: string;
  code: string;
}

type LogLevel = 'info' | 'warn' | 'error';

/**
 * Emit a single-line structured JSON log to the server console. Never include
 * secrets, tokens, or full request bodies. Server-only.
 */
export function structuredLog(
  level: LogLevel,
  event: string,
  data: Record<string, unknown> = {},
): void {
  const line = JSON.stringify({ ts: new Date().toISOString(), level, event, ...data });
  if (level === 'error') console.error(line);
  else if (level === 'warn') console.warn(line);
  else console.log(line);
}

/**
 * Log an unexpected error with its stack on the server, returning only a safe,
 * generic message to clients. The raw error never reaches the response.
 */
export function logError(event: string, error: unknown, meta: Record<string, unknown> = {}): void {
  const message = error instanceof Error ? error.message : String(error);
  const stack = error instanceof Error ? error.stack : undefined;
  structuredLog('error', event, { ...meta, message, stack });
}

/** Build a sanitized JSON error response with a machine-readable code. */
export function apiError(
  status: number,
  code: string,
  message: string,
  extraHeaders?: Record<string, string>,
): NextResponse<ApiErrorBody> {
  return NextResponse.json<ApiErrorBody>(
    { error: message, code },
    { status, headers: extraHeaders },
  );
}

/** Map an honest {@link RunError} code to an appropriate HTTP status. */
export function statusForRunErrorCode(code: RunErrorCode): number {
  switch (code) {
    case 'invalid-url':
      return 400;
    case 'blocked':
      return 403;
    case 'timeout':
      return 504;
    case 'unreachable':
    case 'navigation-failed':
      return 502;
    case 'browser-launch-failed':
      return 503;
    case 'internal':
    default:
      return 500;
  }
}

/**
 * Convert any thrown value into a sanitized API error response. Known
 * {@link RunError}s keep their honest, user-safe message + code; anything else
 * is logged with its stack and returned as a generic 500.
 */
export function toApiError(event: string, error: unknown): NextResponse<ApiErrorBody> {
  if (isRunError(error)) {
    // The internal detail (raw browser error) is logged, never sent to clients.
    structuredLog('warn', event, { code: error.code, internalDetail: error.internalDetail });
    return apiError(statusForRunErrorCode(error.code), error.code, error.message);
  }
  logError(event, error);
  return apiError(500, 'internal', 'Something went wrong running this test. Please try again.');
}
