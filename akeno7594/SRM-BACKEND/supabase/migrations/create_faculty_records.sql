-- Create faculty_records table
CREATE TABLE IF NOT EXISTS public.faculty_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    faculty_id TEXT UNIQUE,
    name TEXT NOT NULL,
    father_name TEXT,
    dob TEXT,
    email TEXT,
    college_email TEXT,
    phone_number TEXT,
    parent_phone_number TEXT,
    department TEXT,
    designation TEXT,
    date_of_joining TEXT,
    status TEXT DEFAULT 'pre_registered' CHECK (status IN ('pre_registered', 'registered')),
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Create unique indexes on email & college_email if not null
CREATE UNIQUE INDEX IF NOT EXISTS faculty_records_email_uidx ON public.faculty_records (email) WHERE email IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS faculty_records_college_email_uidx ON public.faculty_records (college_email) WHERE college_email IS NOT NULL;

-- Enable Row Level Security
ALTER TABLE public.faculty_records ENABLE ROW LEVEL SECURITY;

-- Create Policies
CREATE POLICY "Allow authenticated users to read faculty records" 
    ON public.faculty_records 
    FOR SELECT 
    TO authenticated 
    USING (true);

-- Allow public/anon to read for verification during registration/login
CREATE POLICY "Allow anonymous read for verification" 
    ON public.faculty_records 
    FOR SELECT 
    TO anon 
    USING (true);

-- Create trigger for updated_at
CREATE OR REPLACE FUNCTION update_faculty_records_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_faculty_records_modtime
    BEFORE UPDATE ON public.faculty_records
    FOR EACH ROW
    EXECUTE FUNCTION update_faculty_records_updated_at();
