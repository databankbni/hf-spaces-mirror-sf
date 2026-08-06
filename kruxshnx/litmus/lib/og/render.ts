import 'server-only';

import type { ReactElement } from 'react';
import { ImageResponse } from 'next/og';

import { ogFont } from './font';

/**
 * Render an OG card to PNG via @vercel/og, returning null if generation throws.
 * (@vercel/og's default-font loader builds an invalid file URL on some Windows
 * dev paths; on Linux it works fine. Callers fall back to an SVG card so the
 * route never resets the connection.)
 */
export async function renderPng(element: ReactElement): Promise<Response | null> {
  try {
    const font = await ogFont();
    const image = new ImageResponse(element, {
      width: 1200,
      height: 630,
      fonts: [{ name: 'Noto Sans', data: font, weight: 400, style: 'normal' }],
    });
    const buffer = await image.arrayBuffer();
    return new Response(buffer, {
      headers: {
        'Content-Type': 'image/png',
        'Cache-Control': 'public, max-age=3600, s-maxage=86400',
      },
    });
  } catch {
    return null;
  }
}

const escapeXml = (value: string): string =>
  value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export interface SvgCardOptions {
  title: string;
  subtitle: string;
  scores?: { label: string; score: number; color: string }[];
}

/** Hand-built SVG OG card — a valid image fallback when PNG generation fails. */
export function svgCard({ title, subtitle, scores = [] }: SvgCardOptions): Response {
  const cards = scores
    .map((s, i) => {
      const x = 64 + i * 364;
      return `<g transform="translate(${x},420)"><rect width="340" height="146" rx="16" fill="#141A19" stroke="#283330"/><text x="170" y="86" font-size="64" font-weight="700" fill="${s.color}" text-anchor="middle" font-family="sans-serif">${s.score}</text><text x="170" y="122" font-size="22" fill="#8B9A96" text-anchor="middle" font-family="sans-serif">${escapeXml(s.label)}</text></g>`;
    })
    .join('');
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630"><rect width="1200" height="630" fill="#0C1110"/><rect x="64" y="64" width="44" height="44" rx="10" fill="#2DD4BF"/><text x="124" y="98" font-size="34" font-weight="700" fill="#E6EDEB" font-family="sans-serif">Litmus</text><text x="64" y="208" font-size="28" fill="#8B9A96" font-family="sans-serif">${escapeXml(subtitle)}</text><text x="64" y="282" font-size="60" font-weight="700" fill="#E6EDEB" font-family="sans-serif">${escapeXml(title)}</text>${cards}</svg>`;
  return new Response(svg, {
    headers: { 'Content-Type': 'image/svg+xml', 'Cache-Control': 'public, max-age=3600' },
  });
}
