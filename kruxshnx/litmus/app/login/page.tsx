import type { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';
import { AlertTriangle } from 'lucide-react';

import { getSessionUser } from '@/lib/supabase/auth';
import { isSupabaseBrowserConfigured } from '@/lib/supabase/config';
import { BrandMark } from '@/components/brand-mark';
import { LoginForm } from '@/components/auth/login-form';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

export const metadata: Metadata = {
  title: 'Sign in',
  description: 'Sign in to save your audit history, compare runs, and own your shared reports.',
};

export default async function LoginPage({ searchParams }: { searchParams: { error?: string } }) {
  const user = await getSessionUser();
  if (user) redirect('/history');

  const configured = isSupabaseBrowserConfigured();

  return (
    <div className="container flex min-h-[calc(100vh-8rem)] items-center justify-center py-12">
      <Card className="w-full max-w-md">
        <CardHeader className="items-center text-center">
          <BrandMark className="mb-2 h-8 w-8" />
          <CardTitle className="text-xl">Sign in to Litmus</CardTitle>
          <CardDescription>
            Accounts are optional — testing works without one. Sign in to save history, compare
            runs, and own your shared reports.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {searchParams.error ? (
            <div className="mb-4 flex items-start gap-2 rounded-md border border-severity-error/30 bg-severity-error/10 p-3 text-sm text-severity-error">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>Sign-in didn&apos;t complete. Please try again.</span>
            </div>
          ) : null}

          {configured ? (
            <LoginForm />
          ) : (
            <div className="flex flex-col items-center gap-3 rounded-md border border-border bg-muted/40 p-4 text-center text-sm text-muted-foreground">
              <AlertTriangle className="h-5 w-5 text-severity-warning" />
              <p>Authentication isn&apos;t configured yet. You can still run tests anonymously.</p>
              <Link href="/test" className="font-medium text-primary hover:underline">
                Go to the testing workspace →
              </Link>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
