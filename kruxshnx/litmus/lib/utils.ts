import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

import type { ScoreBand } from '@/lib/testing/types';

/**
 * Merge Tailwind class names, resolving conflicting utilities so the last one
 * wins. Standard shadcn/ui helper used across every component.
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** Clamp a number into the inclusive [min, max] range. */
export function clamp(n: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, n));
}

/** True only for absolute http(s) URLs. */
export function isValidHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === 'http:' || url.protocol === 'https:';
  } catch {
    return false;
  }
}

/**
 * Normalise user input into a canonical http(s) URL, or return null if it can't
 * be a real web address. Adds a default https:// scheme and requires a sane
 * hostname (a dot, or localhost). Does NOT guarantee the URL is reachable.
 */
export function normalizeUrl(input: string): string | null {
  const trimmed = input.trim();
  if (!trimmed) return null;
  const withScheme = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
  if (!isValidHttpUrl(withScheme)) return null;
  try {
    const url = new URL(withScheme);
    if (!url.hostname.includes('.') && url.hostname !== 'localhost') return null;
    return url.toString();
  } catch {
    return null;
  }
}

/** Human-readable byte size, e.g. 1536 → "1.5 KB". */
export function formatBytes(bytes: number, decimals = 1): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'] as const;
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(k)), sizes.length - 1);
  const value = parseFloat((bytes / Math.pow(k, i)).toFixed(decimals));
  return `${value} ${sizes[i] ?? 'B'}`;
}

/** Human-readable millisecond duration, e.g. 4200 → "4.20 s". */
export function formatMs(ms: number): string {
  if (!Number.isFinite(ms)) return '—';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

/** Format a millisecond offset as a `m:ss` video timecode, e.g. 9500 → "0:09". */
export function formatTimecode(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, '0')}`;
}

/** Map a 0–100 score to a health band (Lighthouse-style 90/50 cutoffs). */
export function scoreBand(score: number): ScoreBand {
  if (score >= 90) return 'good';
  if (score >= 50) return 'needs-work';
  return 'poor';
}

/**
 * Generate a URL-safe short id (lowercase alphanumeric) using the platform CSPRNG.
 * Used for `/r/{id}` share links. Works in both the browser and Node 18+.
 */
export function genShortId(length = 10): string {
  const alphabet = '0123456789abcdefghijklmnopqrstuvwxyz';
  const bytes = new Uint8Array(length);
  globalThis.crypto.getRandomValues(bytes);
  let id = '';
  for (let i = 0; i < length; i += 1) {
    id += alphabet[(bytes[i] ?? 0) % alphabet.length];
  }
  return id;
}

/** Truncate text to `max` characters with an ellipsis, on word-ish boundary. */
export function truncate(text: string, max = 80): string {
  if (text.length <= max) return text;
  return `${text.slice(0, max - 1).trimEnd()}…`;
}

/** Extract a friendly host label from a URL string, e.g. "https://a.com/x" → "a.com". */
export function hostLabel(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}
