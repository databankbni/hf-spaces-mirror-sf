-- 1. Table Schema for partner_logos
CREATE TABLE IF NOT EXISTS public.partner_logos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    logo_url TEXT NOT NULL,
    company_name TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Disable Row Level Security (RLS) to bypass all authentication for database operations
ALTER TABLE public.partner_logos DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.alumni_events DISABLE ROW LEVEL SECURITY;

-- 2. Storage Bucket Setup (homepage-assets)
INSERT INTO storage.buckets (id, name, public)
VALUES ('homepage-assets', 'homepage-assets', true)
ON CONFLICT (id) DO UPDATE SET public = true;

-- Remove any existing restrictive RLS storage policies
DROP POLICY IF EXISTS "Allow public read access to homepage-assets objects" ON storage.objects;
DROP POLICY IF EXISTS "Allow admin/faculty to manage homepage-assets objects" ON storage.objects;
DROP POLICY IF EXISTS "Allow public select" ON storage.objects;
DROP POLICY IF EXISTS "Allow public insert" ON storage.objects;
DROP POLICY IF EXISTS "Allow public update" ON storage.objects;
DROP POLICY IF EXISTS "Allow public delete" ON storage.objects;

-- 3. Configure wide-open anonymous access for debugging
CREATE POLICY "Allow public select" ON storage.objects
    FOR SELECT TO public USING (bucket_id = 'homepage-assets');

CREATE POLICY "Allow public insert" ON storage.objects
    FOR INSERT TO public WITH CHECK (bucket_id = 'homepage-assets');

CREATE POLICY "Allow public update" ON storage.objects
    FOR UPDATE TO public USING (bucket_id = 'homepage-assets') WITH CHECK (bucket_id = 'homepage-assets');

CREATE POLICY "Allow public delete" ON storage.objects
    FOR DELETE TO public USING (bucket_id = 'homepage-assets');
