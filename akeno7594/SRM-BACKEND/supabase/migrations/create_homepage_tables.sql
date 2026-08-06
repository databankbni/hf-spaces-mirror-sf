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
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Enable Row Level Security (RLS)
ALTER TABLE public.alumni_spotlights ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.partner_logos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.alumni_events ENABLE ROW LEVEL SECURITY;

-- 1. SELECT policies (Public access)
CREATE POLICY "Allow public read access to spotlights" ON public.alumni_spotlights FOR SELECT USING (true);
CREATE POLICY "Allow public read access to partner logos" ON public.partner_logos FOR SELECT USING (true);
CREATE POLICY "Allow public read access to alumni events" ON public.alumni_events FOR SELECT USING (true);

-- Helper check function/expression: user must exist in public.users table with admin/faculty role
-- 2. WRITE policies (authenticated admin/faculty)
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
