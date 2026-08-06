import type { TestReport } from '@/lib/testing/types';

/**
 * Hand-written Database type matching `supabase/migrations/0001_init.sql`. Keeps
 * the Supabase clients type-safe without a generated types file. If you change
 * the migration, mirror it here.
 */
export interface ProfileRow {
  id: string;
  username: string | null;
  avatar_url: string | null;
  created_at: string;
}

export interface RunRow {
  id: string;
  user_id: string | null;
  url: string;
  tested_at: string;
  performance_score: number | null;
  accessibility_score: number | null;
  seo_score: number | null;
  results: TestReport;
  video_url: string | null;
  created_at: string;
}

export interface SharedReportRow {
  id: string;
  user_id: string | null;
  report: TestReport;
  url: string;
  video_url: string | null;
  view_count: number;
  created_at: string;
}

export interface Database {
  public: {
    Tables: {
      profiles: {
        Row: ProfileRow;
        Insert: Partial<ProfileRow> & { id: string };
        Update: Partial<ProfileRow>;
      };
      runs: {
        Row: RunRow;
        Insert: Omit<RunRow, 'id' | 'created_at' | 'tested_at'> &
          Partial<Pick<RunRow, 'id' | 'created_at' | 'tested_at'>>;
        Update: Partial<RunRow>;
      };
      shared_reports: {
        Row: SharedReportRow;
        Insert: Omit<SharedReportRow, 'created_at' | 'view_count'> &
          Partial<Pick<SharedReportRow, 'created_at' | 'view_count'>>;
        Update: Partial<SharedReportRow>;
      };
    };
    Views: Record<string, never>;
    Functions: {
      increment_share_view_count: {
        Args: { share_id: string };
        Returns: undefined;
      };
    };
    Enums: Record<string, never>;
    CompositeTypes: Record<string, never>;
  };
}
