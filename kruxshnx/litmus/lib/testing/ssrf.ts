import { lookup } from 'node:dns/promises';
import { isIP } from 'node:net';

import { RunError } from './run-error';

/*
 * SSRF protection. Litmus fetches user-submitted URLs server-side (Playwright
 * navigation + the broken-link checker), so without this an attacker could make
 * the server probe internal services or the cloud metadata endpoint
 * (169.254.169.254 → IAM credentials). We block private, loopback, link-local,
 * and reserved addresses — both for IP literals and for resolved hostnames.
 *
 * Set LITMUS_ALLOW_PRIVATE_HOSTS=true to allow local addresses in development.
 */

function parseIPv4(ip: string): [number, number, number, number] | null {
  const parts = ip.split('.');
  if (parts.length !== 4) return null;
  const nums = parts.map((p) => Number(p));
  if (nums.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return null;
  return nums as [number, number, number, number];
}

function isPrivateIPv4(ip: string): boolean {
  const octets = parseIPv4(ip);
  if (!octets) return false;
  const [a, b, c] = octets;
  if (a === 0) return true; // "this" network / 0.0.0.0
  if (a === 10) return true; // 10.0.0.0/8
  if (a === 127) return true; // loopback
  if (a === 169 && b === 254) return true; // link-local (incl. 169.254.169.254 metadata)
  if (a === 172 && b >= 16 && b <= 31) return true; // 172.16.0.0/12
  if (a === 192 && b === 168) return true; // 192.168.0.0/16
  if (a === 100 && b >= 64 && b <= 127) return true; // CGNAT 100.64.0.0/10
  if (a === 192 && b === 0 && c === 0) return true; // 192.0.0.0/24
  if (a === 198 && (b === 18 || b === 19)) return true; // 198.18.0.0/15 benchmarking
  if (a >= 224) return true; // multicast 224.0.0.0/4 + reserved 240.0.0.0/4 + broadcast
  return false;
}

function isPrivateIPv6(ip: string): boolean {
  const lower = ip.toLowerCase().replace(/^\[|\]$/g, '');
  if (lower === '::1' || lower === '::') return true; // loopback / unspecified
  if (/^fe[89ab]/.test(lower)) return true; // link-local fe80::/10
  if (/^f[cd][0-9a-f]{2}:/.test(lower)) return true; // unique-local fc00::/7
  const mapped = /^::ffff:(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})$/i.exec(lower);
  if (mapped && mapped[1]) return isPrivateIPv4(mapped[1]);
  return false;
}

/** True if `ip` (a literal) is a private/loopback/link-local/reserved address. */
export function isPrivateIp(ip: string): boolean {
  const family = isIP(ip);
  if (family === 4) return isPrivateIPv4(ip);
  if (family === 6) return isPrivateIPv6(ip);
  return false;
}

const BLOCKED_HOSTNAMES = new Set(['metadata', 'metadata.google.internal']);
const BLOCKED_SUFFIXES = ['.localhost', '.local', '.internal', '.intranet', '.lan'];

/**
 * Synchronous, no-DNS check: blocks localhost, obviously-internal suffixes, and
 * private IP literals. Used to cheaply filter link targets before fetching.
 */
export function isProbablyPrivateHost(hostname: string): boolean {
  let host = hostname.toLowerCase();
  if (host.startsWith('[') && host.endsWith(']')) host = host.slice(1, -1);
  if (host === 'localhost' || BLOCKED_HOSTNAMES.has(host)) return true;
  if (BLOCKED_SUFFIXES.some((s) => host.endsWith(s))) return true;
  if (isIP(host) && isPrivateIp(host)) return true;
  return false;
}

/**
 * Throw a {@link RunError} unless `url` is an http(s) URL pointing at a public
 * address. Resolves hostnames and checks every resolved IP. No-op when
 * LITMUS_ALLOW_PRIVATE_HOSTS=true.
 */
export async function assertPublicUrl(url: string): Promise<void> {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    throw new RunError('invalid-url', "That doesn't look like a valid website URL.");
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new RunError('invalid-url', 'Only http and https URLs can be tested.');
  }
  if (process.env.LITMUS_ALLOW_PRIVATE_HOSTS === 'true') return;

  let host = parsed.hostname.toLowerCase();
  if (host.startsWith('[') && host.endsWith(']')) host = host.slice(1, -1);

  if (isProbablyPrivateHost(host)) throw blockedPrivate();

  if (isIP(host)) {
    if (isPrivateIp(host)) throw blockedPrivate();
    return;
  }

  let addresses: { address: string }[];
  try {
    addresses = await lookup(host, { all: true });
  } catch {
    throw new RunError('unreachable', "Couldn't resolve this URL's address. The site may be down.");
  }
  if (addresses.length === 0) {
    throw new RunError('unreachable', "Couldn't resolve this URL's address.");
  }
  for (const { address } of addresses) {
    if (isPrivateIp(address)) throw blockedPrivate();
  }
}

function blockedPrivate(): RunError {
  return new RunError(
    'blocked',
    'For security, Litmus only audits public websites — this URL points to a private, local, or internal address.',
  );
}
