import 'server-only';

import { readFile } from 'node:fs/promises';
import path from 'node:path';

let cached: ArrayBuffer | null = null;

/**
 * Load the OG card font as an ArrayBuffer (cached). We pass the font to
 * `ImageResponse` explicitly because @vercel/og's default font loader builds an
 * invalid file URL on Windows paths — providing the font avoids that path
 * entirely and works on every platform.
 */
export async function ogFont(): Promise<ArrayBuffer> {
  if (cached) return cached;
  const buffer = await readFile(path.join(process.cwd(), 'assets', 'og-font.ttf'));
  cached = buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.byteLength);
  return cached;
}
