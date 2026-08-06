/** Security headers applied to every response. */
const securityHeaders = [
  { key: 'X-Content-Type-Options', value: 'nosniff' },
  { key: 'X-Frame-Options', value: 'SAMEORIGIN' },
  { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
  { key: 'X-DNS-Prefetch-Control', value: 'off' },
  { key: 'Strict-Transport-Security', value: 'max-age=63072000; includeSubDomains' },
  {
    key: 'Permissions-Policy',
    value: 'camera=(), microphone=(), geolocation=(), browsing-topics=()',
  },
];

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Don't advertise the framework/version.
  poweredByHeader: false,
  // We render avatars/screenshots with plain <img>, not next/image — disabling
  // the optimizer removes the /_next/image attack surface (image-optimizer DoS).
  images: { unoptimized: true },
  async headers() {
    return [{ source: '/:path*', headers: securityHeaders }];
  },
  experimental: {
    // Playwright + its browser binaries must run in a real Node server process,
    // not bundled into a serverless/edge function. Keep them external to the
    // server bundle so the runtime resolves the installed package + browsers.
    serverComponentsExternalPackages: ['playwright', 'playwright-core'],
    // The test runner can stream long responses; allow generous server action limits.
    serverActions: {
      bodySizeLimit: '4mb',
    },
    // Ensure the OG font is traced into the production server output.
    outputFileTracingIncludes: {
      '/api/og': ['./assets/og-font.ttf'],
      '/r/[id]/og': ['./assets/og-font.ttf'],
    },
  },
};

export default nextConfig;
