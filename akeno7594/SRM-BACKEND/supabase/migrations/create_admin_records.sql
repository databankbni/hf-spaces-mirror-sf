-- Create admin_records table
CREATE TABLE IF NOT EXISTS public.admin_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    admin_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    email TEXT,
    phone_number TEXT,
    department TEXT,
    designation TEXT,
    status TEXT DEFAULT 'pre_registered' CHECK (status IN ('pre_registered', 'registered')),
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Enable Row Level Security
ALTER TABLE public.admin_records ENABLE ROW LEVEL SECURITY;

-- Create Policies
CREATE POLICY "Allow public select for login/verification" 
    ON public.admin_records 
    FOR SELECT 
    USING (true);

-- Insert baseline administrator record for Vega
INSERT INTO public.admin_records (admin_id, name, email, department, designation, status)
VALUES ('ADMIN-VEGA-001', 'Vega', 'admin@srmist.edu.in', 'Administration', 'System Administrator', 'pre_registered')
ON CONFLICT (admin_id) DO NOTHING;
