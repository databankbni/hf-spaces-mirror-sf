'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Github, Menu } from 'lucide-react';

import { cn } from '@/lib/utils';
import { useAuthUser } from '@/lib/supabase/use-auth-user';
import { Button } from '@/components/ui/button';
import { BrandMark } from '@/components/brand-mark';
import { ThemeToggle } from '@/components/theme-toggle';
import { AuthButton } from '@/components/auth-button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';

const NAV_LINKS = [
  { href: '/test', label: 'Test' },
  { href: '/history', label: 'History' },
  { href: '/compare', label: 'Compare' },
] as const;

const GITHUB_URL = 'https://github.com/kruxshnx/litmus';

/**
 * Top navigation shell carried over from TestForge: brand mark → home, the
 * three workspace links, GitHub, theme toggle, and an auth control. The auth
 * control is a Sign-in link in Phase 1; it becomes an avatar menu once auth is
 * wired (Phase 6). Condenses to a single menu on mobile.
 */
export function Navbar() {
  const pathname = usePathname();
  const { user, ready, configured } = useAuthUser();
  const showMobileSignIn = configured && ready && !user;

  return (
    <header className="sticky top-0 z-40 w-full border-b border-border bg-background/80 backdrop-blur supports-[backdrop-filter]:bg-background/60">
      <div className="container flex h-16 items-center justify-between">
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-2" aria-label="Litmus home">
            <BrandMark />
            <span className="text-lg font-semibold tracking-tight">Litmus</span>
          </Link>
          <nav className="hidden items-center gap-1 md:flex" aria-label="Primary">
            {NAV_LINKS.map((link) => {
              const active = pathname === link.href || pathname.startsWith(`${link.href}/`);
              return (
                <Button
                  key={link.href}
                  asChild
                  variant="ghost"
                  size="sm"
                  className={cn('text-muted-foreground', active && 'text-foreground')}
                >
                  <Link href={link.href} aria-current={active ? 'page' : undefined}>
                    {link.label}
                  </Link>
                </Button>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-1">
          <Button asChild variant="ghost" size="icon" className="hidden sm:inline-flex">
            <a href={GITHUB_URL} target="_blank" rel="noreferrer" aria-label="GitHub repository">
              <Github className="h-5 w-5" />
            </a>
          </Button>
          <ThemeToggle />
          <div className="ml-1">
            <AuthButton />
          </div>

          {/* Mobile menu */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild className="md:hidden">
              <Button variant="ghost" size="icon" aria-label="Open menu">
                <Menu className="h-5 w-5" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-44">
              {NAV_LINKS.map((link) => (
                <DropdownMenuItem key={link.href} asChild>
                  <Link href={link.href}>{link.label}</Link>
                </DropdownMenuItem>
              ))}
              <DropdownMenuSeparator />
              {showMobileSignIn ? (
                <DropdownMenuItem asChild>
                  <Link href="/login">Sign in</Link>
                </DropdownMenuItem>
              ) : null}
              <DropdownMenuItem asChild>
                <a href={GITHUB_URL} target="_blank" rel="noreferrer">
                  <Github className="mr-2" /> GitHub
                </a>
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </header>
  );
}
