'use client';

import * as React from 'react';
import type { User } from '@supabase/supabase-js';

import { createClient } from './client';

/** A minimal, UI-friendly view of the signed-in user (client-side). */
export interface AuthUser {
  email: string | null;
  username: string | null;
  avatarUrl: string | null;
}

function mapUser(user: User | null): AuthUser | null {
  if (!user) return null;
  const meta = user.user_metadata ?? {};
  const username =
    (typeof meta.user_name === 'string' && meta.user_name) ||
    (typeof meta.full_name === 'string' && meta.full_name) ||
    (typeof meta.name === 'string' && meta.name) ||
    null;
  return {
    email: user.email ?? null,
    username,
    avatarUrl: typeof meta.avatar_url === 'string' ? meta.avatar_url : null,
  };
}

/**
 * Client-side auth state, shared by every component that needs to reflect
 * signed-in/out status (AuthButton's avatar menu, Navbar's mobile menu) so
 * they never disagree with each other.
 */
export function useAuthUser(): { user: AuthUser | null; ready: boolean; configured: boolean } {
  const supabase = React.useMemo(() => createClient(), []);
  const [user, setUser] = React.useState<AuthUser | null>(null);
  const [ready, setReady] = React.useState(false);

  React.useEffect(() => {
    if (!supabase) {
      setReady(true);
      return;
    }
    let active = true;
    void supabase.auth.getUser().then(({ data }) => {
      if (!active) return;
      setUser(mapUser(data.user));
      setReady(true);
    });
    const { data: sub } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(mapUser(session?.user ?? null));
    });
    return () => {
      active = false;
      sub.subscription.unsubscribe();
    };
  }, [supabase]);

  return { user, ready, configured: Boolean(supabase) };
}
