-- Create alumni_records table
CREATE TABLE IF NOT EXISTS public.alumni_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    register_number TEXT UNIQUE,
    name TEXT NOT NULL,
    dob TEXT,
    department TEXT,
    batch TEXT,
    graduation_year INTEGER,
    phone_number TEXT,
    email TEXT,
    personal_email TEXT,
    status TEXT DEFAULT 'pre_registered' CHECK (status IN ('pre_registered', 'registered')),
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Create unique index on email if not null
CREATE UNIQUE INDEX IF NOT EXISTS alumni_records_email_uidx ON public.alumni_records (email) WHERE email IS NOT NULL;

-- Enable Row Level Security
ALTER TABLE public.alumni_records ENABLE ROW LEVEL SECURITY;

-- Create Policies
CREATE POLICY "Allow authenticated users to read alumni records" 
    ON public.alumni_records 
    FOR SELECT 
    TO authenticated 
    USING (true);

-- Allow public/anon to read for verification during registration/login
CREATE POLICY "Allow anonymous read for verification" 
    ON public.alumni_records 
    FOR SELECT 
    TO anon 
    USING (true);

-- Create trigger for updated_at
CREATE OR REPLACE FUNCTION update_alumni_records_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_alumni_records_modtime
    BEFORE UPDATE ON public.alumni_records
    FOR EACH ROW
    EXECUTE FUNCTION update_alumni_records_updated_at();
