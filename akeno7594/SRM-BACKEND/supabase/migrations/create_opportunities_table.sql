-- Create public.opportunities table
CREATE TABLE IF NOT EXISTS public.opportunities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('Job', 'Internship')),
    location TEXT DEFAULT 'Remote',
    salary TEXT DEFAULT 'Competitive',
    skills TEXT[] DEFAULT '{}',
    description TEXT DEFAULT 'Please click Register/Apply to view details and submit your application.',
    applicants_count INTEGER DEFAULT 0,
    approved BOOLEAN DEFAULT true,
    status TEXT DEFAULT 'Published',
    link_to_apply TEXT NOT NULL,
    publisher_id TEXT DEFAULT 'admin',
    publisher_name TEXT DEFAULT 'Admin',
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Enable Row Level Security (RLS)
ALTER TABLE public.opportunities ENABLE ROW LEVEL SECURITY;

-- SELECT policy: Allow public read access
CREATE POLICY "Allow public read access to opportunities" 
ON public.opportunities FOR SELECT USING (true);

-- WRITE policy: Allow authenticated admin, faculty, or alumni to manage/publish opportunities
CREATE POLICY "Allow admin/faculty/alumni to manage opportunities" 
ON public.opportunities FOR ALL TO authenticated
USING (
    EXISTS (
        SELECT 1 FROM public.users 
        WHERE users.email = auth.jwt() ->> 'email' 
        AND users.role IN ('admin', 'faculty', 'alumni')
    )
)
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.users 
        WHERE users.email = auth.jwt() ->> 'email' 
        AND users.role IN ('admin', 'faculty', 'alumni')
    )
);

-- For bypass auth or anonymous dev, allow inserts
CREATE POLICY "Allow anonymous inserts for dev"
ON public.opportunities FOR INSERT TO anon, authenticated
WITH CHECK (true);

CREATE POLICY "Allow anonymous updates for dev"
ON public.opportunities FOR UPDATE TO anon, authenticated
USING (true);

CREATE POLICY "Allow anonymous deletes for dev"
ON public.opportunities FOR DELETE TO anon, authenticated
USING (true);
