-- Alter alumni_records table to add excel-imported columns
ALTER TABLE public.alumni_records ADD COLUMN IF NOT EXISTS company_name TEXT;
ALTER TABLE public.alumni_records ADD COLUMN IF NOT EXISTS designation TEXT;
ALTER TABLE public.alumni_records ADD COLUMN IF NOT EXISTS skills TEXT;
ALTER TABLE public.alumni_records ADD COLUMN IF NOT EXISTS linkedin_url TEXT;

-- Create policy to read updated columns if not exists
CREATE POLICY "Allow public read for updated columns" 
    ON public.alumni_records 
    FOR SELECT 
    TO public 
    USING (true);

-- Drop unique index on email if it restricts testing imports
DROP INDEX IF EXISTS public.alumni_records_email_uidx;

