import type { Metadata, Viewport } from 'next';
import { GeistSans } from 'geist/font/sans';
import { GeistMono } from 'geist/font/mono';
import { Toaster } from 'sonner';

import './globals.css';
import { cn } from '@/lib/utils';
import { ThemeProvider } from '@/components/theme-provider';
import { Navbar } from '@/components/navbar';
import { SiteFooter } from '@/components/site-footer';

// Use `||` (not `??`) so an empty-string env var — e.g. an unset Docker build
// arg, which becomes "" rather than undefined — also falls back to a valid URL.
const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || 'http://localhost:3000';

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: 'Litmus — Test your website like a pro',
    template: '%s · Litmus',
  },
  description:
    'Real performance, accessibility, and SEO checks for any website — with a video of exactly what happened. No signup required to try.',
  applicationName: 'Litmus',
  keywords: [
    'website testing',
    'performance audit',
    'accessibility',
    'WCAG',
    'SEO',
    'Core Web Vitals',
    'Lighthouse alternative',
  ],
  authors: [{ name: 'Govind' }],
  openGraph: {
    type: 'website',
    title: 'Litmus — Test your website like a pro',
    description:
      'Real performance, accessibility, and SEO checks — with a video of exactly what happened.',
    url: siteUrl,
    siteName: 'Litmus',
    images: [{ url: '/api/og', width: 1200, height: 630 }],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'Litmus — Test your website like a pro',
    description:
      'Real performance, accessibility, and SEO checks — with a video of exactly what happened.',
    images: ['/api/og'],
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#FBFAF7' },
    { media: '(prefers-color-scheme: dark)', color: '#0C1110' },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={cn(GeistSans.variable, GeistMono.variable)}>
      <body className="min-h-screen bg-background font-sans antialiased">
        <ThemeProvider attribute="class" defaultTheme="dark" enableSystem disableTransitionOnChange>
          <div className="relative flex min-h-screen flex-col">
            <Navbar />
            <main className="flex-1">{children}</main>
            <SiteFooter />
          </div>
          <Toaster richColors closeButton position="bottom-right" />
        </ThemeProvider>
      </body>
    </html>
  );
}
