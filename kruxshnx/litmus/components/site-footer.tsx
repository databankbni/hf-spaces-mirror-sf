import Link from 'next/link';

import { BrandMark } from '@/components/brand-mark';

/**
 * Minimal site footer — brand, honest positioning, and source link. Litmus is
 * open-source and signup-free to try; the footer states that plainly.
 */
export function SiteFooter() {
  return (
    <footer className="border-t border-border">
      <div className="container flex flex-col items-center justify-between gap-4 py-8 text-sm text-muted-foreground sm:flex-row">
        <div className="flex items-center gap-2">
          <BrandMark className="h-5 w-5" />
          <span>
            <span className="font-medium text-foreground">Litmus</span> — real performance,
            accessibility & SEO checks.
          </span>
        </div>
        <nav className="flex items-center gap-5" aria-label="Footer">
          <Link href="/test" className="hover:text-foreground">
            Run a test
          </Link>
          <a
            href="https://github.com/kruxshnx/litmus"
            target="_blank"
            rel="noreferrer"
            className="hover:text-foreground"
          >
            Open source
          </a>
        </nav>
      </div>
    </footer>
  );
}
