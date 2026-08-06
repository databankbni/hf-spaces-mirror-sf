import Link from 'next/link';
import {
  Activity,
  Accessibility,
  Search,
  ShieldCheck,
  GitBranch,
  Video,
  Radio,
  Smartphone,
  TrendingUp,
  GitCompare,
  Share2,
  ArrowRight,
} from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Reveal } from '@/components/marketing/reveal';
import { HeroPreview } from '@/components/marketing/hero-preview';
import { HeroUrlForm } from './hero-url-form';

const TRUST = [
  { icon: ShieldCheck, label: 'No signup to try' },
  { icon: GitBranch, label: 'Open source (MIT)' },
  { icon: Video, label: 'Session video of every run' },
] as const;

const STANDOUT = [
  {
    icon: Radio,
    title: 'Watch it test, live',
    body: 'Hit run and watch the actual headless browser load your page in real time, beside the checks ticking through.',
  },
  {
    icon: Video,
    title: 'Video deep-links to failures',
    body: 'A layout shift or JS crash links straight to the moment it happened in the session recording. See the failure, don’t just read it.',
  },
  {
    icon: Smartphone,
    title: 'Desktop & mobile',
    body: 'Test as a real phone — emulated viewport, touch, and a CPU throttle — with mobile-specific tap-target and PWA checks.',
  },
  {
    icon: TrendingUp,
    title: 'Score history & trends',
    body: 'Re-test over time and watch the line climb. Every run is timestamped because live sites change.',
  },
  {
    icon: GitCompare,
    title: 'Before/after & competitors',
    body: 'Diff two runs to see exactly what improved or regressed, or line your site up against a competitor.',
  },
  {
    icon: Share2,
    title: 'Shareable reports',
    body: 'Every result gets a clean public link with an Open Graph card — a portfolio-ready artifact that unfurls on socials.',
  },
] as const;

const WHAT_IT_TESTS = [
  {
    icon: Activity,
    title: 'Performance',
    body: 'Load time, Core Web Vitals (LCP, CLS, INP proxy), page weight, request count, and render-blocking resources — measured from a real browser load.',
  },
  {
    icon: Accessibility,
    title: 'Accessibility',
    body: 'WCAG checks: missing alt text, colour contrast computed from real colours, heading order, form labels, ARIA, and tap targets — each citing its criterion.',
  },
  {
    icon: Search,
    title: 'SEO & best practices',
    body: 'Title & meta, headings, mobile viewport, structured data, HTTPS, security headers, broken links, JS errors, and PWA installability.',
  },
] as const;

export default function LandingPage() {
  return (
    <div className="flex flex-col">
      {/* Hero */}
      <section className="container grid items-center gap-12 py-16 md:py-24 lg:grid-cols-2">
        <div className="flex flex-col gap-6">
          <div className="inline-flex w-fit items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-xs text-muted-foreground">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-primary opacity-60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-primary" />
            </span>
            Real headless-browser audits — not estimates
          </div>

          <h1 className="text-balance text-4xl font-semibold tracking-tight md:text-6xl">
            Test your website like a <span className="text-primary">pro</span>.
          </h1>
          <p className="max-w-xl text-balance text-lg text-muted-foreground">
            Real performance, accessibility, and SEO checks for any URL — with a video of exactly
            what happened, so you can watch the moment something broke.
          </p>

          <HeroUrlForm />

          <ul className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-muted-foreground">
            {TRUST.map((item) => (
              <li key={item.label} className="flex items-center gap-2">
                <item.icon className="h-4 w-4 text-primary" />
                {item.label}
              </li>
            ))}
          </ul>
        </div>

        <Reveal delay={0.1}>
          <HeroPreview />
        </Reveal>
      </section>

      {/* Standout features */}
      <section className="border-t border-border bg-card/40">
        <div className="container py-16 md:py-20">
          <Reveal>
            <h2 className="mb-2 text-center text-2xl font-semibold tracking-tight md:text-3xl">
              Built to show, not just tell
            </h2>
            <p className="mx-auto mb-10 max-w-2xl text-center text-muted-foreground">
              Lighthouse gives you a number. Litmus shows you the run — live — and links every
              failure to the moment it happened.
            </p>
          </Reveal>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {STANDOUT.map((card, i) => (
              <Reveal key={card.title} delay={(i % 3) * 0.06}>
                <div className="h-full rounded-lg border border-border bg-popover p-6 shadow-sm">
                  <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-md bg-primary/10 text-primary">
                    <card.icon className="h-5 w-5" />
                  </div>
                  <h3 className="mb-2 text-base font-semibold">{card.title}</h3>
                  <p className="text-sm leading-relaxed text-muted-foreground">{card.body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* What it tests */}
      <section className="border-t border-border">
        <div className="container py-16 md:py-20">
          <Reveal>
            <h2 className="mb-2 text-center text-2xl font-semibold tracking-tight md:text-3xl">
              Three real test engines
            </h2>
            <p className="mx-auto mb-10 max-w-2xl text-center text-muted-foreground">
              Every result is a real measurement with a plain-English explanation and the exact
              evidence — element, selector, line, or metric. No black-box scores.
            </p>
          </Reveal>
          <div className="grid gap-5 md:grid-cols-3">
            {WHAT_IT_TESTS.map((card, i) => (
              <Reveal key={card.title} delay={i * 0.06}>
                <div className="h-full rounded-lg border border-border bg-card p-6 shadow-sm">
                  <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-md bg-primary/10 text-primary">
                    <card.icon className="h-5 w-5" />
                  </div>
                  <h3 className="mb-2 text-base font-semibold">{card.title}</h3>
                  <p className="text-sm leading-relaxed text-muted-foreground">{card.body}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* Final CTA */}
      <section className="border-t border-border bg-card/40">
        <div className="container flex flex-col items-center gap-5 py-16 text-center md:py-20">
          <Reveal>
            <h2 className="text-2xl font-semibold tracking-tight md:text-3xl">
              Run your first audit in seconds
            </h2>
            <p className="mt-2 max-w-xl text-muted-foreground">
              No account needed. Paste a URL, watch it run, and get an explained, shareable report.
            </p>
          </Reveal>
          <Button asChild size="lg">
            <Link href="/test">
              Test a website <ArrowRight />
            </Link>
          </Button>
        </div>
      </section>
    </div>
  );
}
