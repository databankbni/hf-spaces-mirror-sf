-- Create events table
CREATE TABLE IF NOT EXISTS public.events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    description TEXT,
    date TEXT NOT NULL,
    time TEXT,
    location TEXT,
    type TEXT,
    "coverImage" TEXT,
    attendees TEXT[] DEFAULT '{}',
    "createdBy" TEXT,
    "createdByName" TEXT,
    "createdAt" TIMESTAMPTZ DEFAULT now()
);

-- Enable Row Level Security (RLS)
ALTER TABLE public.events ENABLE ROW LEVEL SECURITY;

-- Create policies to allow access
CREATE POLICY "Allow public read access to events" ON public.events FOR SELECT USING (true);
CREATE POLICY "Allow authenticated users to insert events" ON public.events FOR INSERT WITH CHECK (true);
CREATE POLICY "Allow authenticated users to update events" ON public.events FOR UPDATE USING (true);
CREATE POLICY "Allow authenticated users to delete events" ON public.events FOR DELETE USING (true);
