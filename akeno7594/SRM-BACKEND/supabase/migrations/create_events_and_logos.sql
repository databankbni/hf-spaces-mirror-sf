-- Create alumni_spotlights table
CREATE TABLE IF NOT EXISTS public.alumni_spotlights (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    batch TEXT,
    department TEXT,
    designation TEXT,
    company_name TEXT,
    quote TEXT,
    image_url TEXT,
    location TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Create partner_logos table
CREATE TABLE IF NOT EXISTS public.partner_logos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    logo_url TEXT NOT NULL,
    company_name TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Create alumni_events table
CREATE TABLE IF NOT EXISTS public.alumni_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    description TEXT,
    date TEXT NOT NULL,
    time TEXT,
    venue TEXT,
    brochure_url TEXT,
    created_by TEXT,
    is_visible BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Enable Row Level Security (RLS) on tables
ALTER TABLE public.alumni_spotlights ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.partner_logos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.alumni_events ENABLE ROW LEVEL SECURITY;

-- Drop existing policies if any to prevent conflicts
DROP POLICY IF EXISTS "Allow public read access to spotlights" ON public.alumni_spotlights;
DROP POLICY IF EXISTS "Allow public read access to partner logos" ON public.partner_logos;
DROP POLICY IF EXISTS "Allow public read access to alumni events" ON public.alumni_events;
DROP POLICY IF EXISTS "Allow admin/faculty to manage spotlights" ON public.alumni_spotlights;
DROP POLICY IF EXISTS "Allow admin/faculty to manage partner logos" ON public.partner_logos;
DROP POLICY IF EXISTS "Allow admin/faculty to manage alumni events" ON public.alumni_events;

-- SELECT policies (Public access)
CREATE POLICY "Allow public read access to spotlights" ON public.alumni_spotlights FOR SELECT USING (true);
CREATE POLICY "Allow public read access to partner logos" ON public.partner_logos FOR SELECT USING (true);
CREATE POLICY "Allow public read access to alumni events" ON public.alumni_events FOR SELECT USING (true);

-- WRITE policies (authenticated admin/faculty)
CREATE POLICY "Allow admin/faculty to manage spotlights" ON public.alumni_spotlights
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.users WHERE users.email = auth.jwt() ->> 'email' AND users.role IN ('admin', 'faculty')))
    WITH CHECK (EXISTS (SELECT 1 FROM public.users WHERE users.email = auth.jwt() ->> 'email' AND users.role IN ('admin', 'faculty')));

CREATE POLICY "Allow admin/faculty to manage partner logos" ON public.partner_logos
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.users WHERE users.email = auth.jwt() ->> 'email' AND users.role IN ('admin', 'faculty')))
    WITH CHECK (EXISTS (SELECT 1 FROM public.users WHERE users.email = auth.jwt() ->> 'email' AND users.role IN ('admin', 'faculty')));

CREATE POLICY "Allow admin/faculty to manage alumni events" ON public.alumni_events
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.users WHERE users.email = auth.jwt() ->> 'email' AND users.role IN ('admin', 'faculty')))
    WITH CHECK (EXISTS (SELECT 1 FROM public.users WHERE users.email = auth.jwt() ->> 'email' AND users.role IN ('admin', 'faculty')));

-- Create storage bucket if not exists
INSERT INTO storage.buckets (id, name, public)
VALUES ('homepage-assets', 'homepage-assets', true)
ON CONFLICT (id) DO NOTHING;

-- Drop existing storage policies if any to prevent conflicts
DROP POLICY IF EXISTS "Allow public read access to homepage-assets objects" ON storage.objects;
DROP POLICY IF EXISTS "Allow admin/faculty to manage homepage-assets objects" ON storage.objects;

-- Create storage policies
CREATE POLICY "Allow public read access to homepage-assets objects"
ON storage.objects FOR SELECT TO public
USING (bucket_id = 'homepage-assets');

CREATE POLICY "Allow admin/faculty to manage homepage-assets objects"
ON storage.objects FOR ALL TO authenticated
USING (
    bucket_id = 'homepage-assets'
    AND EXISTS (
        SELECT 1 FROM public.users
        WHERE users.email = auth.jwt() ->> 'email'
        AND users.role IN ('admin', 'faculty')
    )
)
WITH CHECK (
    bucket_id = 'homepage-assets'
    AND EXISTS (
        SELECT 1 FROM public.users
        WHERE users.email = auth.jwt() ->> 'email'
        AND users.role IN ('admin', 'faculty')
    )
);
