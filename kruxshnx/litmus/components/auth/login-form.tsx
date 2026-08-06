'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import { Github, Loader2, Mail } from 'lucide-react';

import { createClient } from '@/lib/supabase/client';
import { SUPABASE_ANON_KEY, SUPABASE_URL } from '@/lib/supabase/config';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

/** Which external auth providers Supabase actually has enabled. */
interface EnabledProviders {
  google: boolean;
  github: boolean;
}

/** Google's "G" brand mark (lucide ships no brand icons). */
function GoogleIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1Z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A11 11 0 0 0 12 23Z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.1a6.6 6.6 0 0 1 0-4.2V7.06H2.18a11 11 0 0 0 0 9.88l3.66-2.84Z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1A11 11 0 0 0 2.18 7.06l3.66 2.84C6.71 7.3 9.14 5.38 12 5.38Z"
      />
    </svg>
  );
}

/**
 * Email/password + Google + GitHub sign-in. Requires Supabase to be configured;
 * the page guards that and renders an honest notice otherwise.
 */
export function LoginForm() {
  const router = useRouter();
  const supabase = React.useMemo(() => createClient(), []);
  const [mode, setMode] = React.useState<'signin' | 'signup'>('signin');
  const [email, setEmail] = React.useState('');
  const [password, setPassword] = React.useState('');
  const [pending, setPending] = React.useState<null | 'email' | 'google' | 'github'>(null);
  // Null until we've checked which OAuth providers Supabase has enabled, so we
  // never show a button that would just error on click.
  const [providers, setProviders] = React.useState<EnabledProviders | null>(null);

  const siteUrl = typeof window !== 'undefined' ? window.location.origin : '';

  React.useEffect(() => {
    if (!SUPABASE_URL || !SUPABASE_ANON_KEY) return;
    let active = true;
    void fetch(`${SUPABASE_URL}/auth/v1/settings`, { headers: { apikey: SUPABASE_ANON_KEY } })
      .then((res) => (res.ok ? res.json() : null))
      .then((json: { external?: Record<string, boolean> } | null) => {
        if (!active) return;
        const external = json?.external ?? {};
        setProviders({ google: Boolean(external.google), github: Boolean(external.github) });
      })
      .catch(() => {
        if (active) setProviders({ google: false, github: false });
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleOAuth(provider: 'google' | 'github') {
    if (!supabase) return;
    setPending(provider);
    const { error } = await supabase.auth.signInWithOAuth({
      provider,
      options: { redirectTo: `${siteUrl}/api/auth/callback` },
    });
    if (error) {
      toast.error(error.message);
      setPending(null);
    }
  }

  async function handleEmail(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) return;
    setPending('email');
    if (mode === 'signin') {
      const { error } = await supabase.auth.signInWithPassword({ email, password });
      if (error) toast.error(error.message);
      else {
        router.push('/history');
        router.refresh();
        return;
      }
    } else {
      const { data, error } = await supabase.auth.signUp({
        email,
        password,
        options: { emailRedirectTo: `${siteUrl}/api/auth/callback` },
      });
      if (error) {
        toast.error(error.message);
      } else if (data.session) {
        // Email confirmation is off — the user is signed in immediately.
        toast.success('Account created');
        router.push('/history');
        router.refresh();
        return;
      } else {
        toast.success('Account created — check your email to confirm, then sign in.');
        setMode('signin');
      }
    }
    setPending(null);
  }

  const showOAuth = Boolean(providers && (providers.google || providers.github));

  return (
    <div className="flex flex-col gap-4">
      {showOAuth && providers ? (
        <>
          <div className="grid gap-2">
            {providers.google ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => handleOAuth('google')}
                disabled={pending !== null}
              >
                {pending === 'google' ? (
                  <Loader2 className="animate-spin" />
                ) : (
                  <GoogleIcon className="h-4 w-4" />
                )}
                Continue with Google
              </Button>
            ) : null}
            {providers.github ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => handleOAuth('github')}
                disabled={pending !== null}
              >
                {pending === 'github' ? <Loader2 className="animate-spin" /> : <Github />}
                Continue with GitHub
              </Button>
            ) : null}
          </div>

          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <span className="w-full border-t border-border" />
            </div>
            <div className="relative flex justify-center text-xs">
              <span className="bg-card px-2 text-muted-foreground">or with email</span>
            </div>
          </div>
        </>
      ) : null}

      <form onSubmit={handleEmail} className="grid gap-3">
        <div className="grid gap-1.5">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
            required
            minLength={6}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Button type="submit" disabled={pending !== null}>
          {pending === 'email' ? <Loader2 className="animate-spin" /> : <Mail />}
          {mode === 'signin' ? 'Sign in' : 'Create account'}
        </Button>
      </form>

      <p className="text-center text-sm text-muted-foreground">
        {mode === 'signin' ? "Don't have an account? " : 'Already have an account? '}
        <button
          type="button"
          className="font-medium text-primary hover:underline"
          onClick={() => setMode((m) => (m === 'signin' ? 'signup' : 'signin'))}
        >
          {mode === 'signin' ? 'Sign up' : 'Sign in'}
        </button>
      </p>
    </div>
  );
}
