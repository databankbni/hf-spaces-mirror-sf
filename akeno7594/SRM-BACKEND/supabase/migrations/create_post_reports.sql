-- Create post_reports table to log reported posts
CREATE TABLE IF NOT EXISTS public.post_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    post_id UUID NOT NULL REFERENCES public.posts(id) ON DELETE CASCADE,
    reporter_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    details TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Enable Row Level Security (RLS)
ALTER TABLE public.post_reports ENABLE ROW LEVEL SECURITY;

-- Drop existing policies if they exist to prevent duplication
DROP POLICY IF EXISTS "Allow public read access to post_reports" ON public.post_reports;
DROP POLICY IF EXISTS "Allow write access to post_reports" ON public.post_reports;
DROP POLICY IF EXISTS "Allow delete access to post_reports" ON public.post_reports;

-- Create policies
CREATE POLICY "Allow public read access to post_reports" ON public.post_reports FOR SELECT USING (true);
CREATE POLICY "Allow write access to post_reports" ON public.post_reports FOR INSERT WITH CHECK (true);
CREATE POLICY "Allow delete access to post_reports" ON public.post_reports FOR DELETE USING (true);
