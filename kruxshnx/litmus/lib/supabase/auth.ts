import { createClient } from './server';

/** A minimal, UI-friendly view of the signed-in user. */
export interface SessionUser {
  id: string;
  email: string | null;
  username: string | null;
  avatarUrl: string | null;
}

/**
 * Resolve the current user server-side (validated against Supabase, not just the
 * cookie). Returns null when signed out or when Supabase is not configured.
 */
export async function getSessionUser(): Promise<SessionUser | null> {
  const supabase = createClient();
  if (!supabase) return null;

  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) return null;

  const meta = user.user_metadata ?? {};
  const username =
    (typeof meta.user_name === 'string' && meta.user_name) ||
    (typeof meta.full_name === 'string' && meta.full_name) ||
    (typeof meta.name === 'string' && meta.name) ||
    (user.email ? user.email.split('@')[0] : null) ||
    null;
  const avatarUrl = typeof meta.avatar_url === 'string' ? meta.avatar_url : null;

  return { id: user.id, email: user.email ?? null, username, avatarUrl };
}
