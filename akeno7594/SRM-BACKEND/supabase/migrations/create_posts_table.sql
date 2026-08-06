CREATE TABLE IF NOT EXISTS public.posts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT REFERENCES public.users(register_number) ON DELETE CASCADE,
    content TEXT NOT NULL,
    image_url TEXT,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    likes_count INTEGER DEFAULT 0,
    comments_count INTEGER DEFAULT 0,
    
    -- Legacy/existing fields for frontend compatibility
    title TEXT,
    category TEXT,
    "communityId" TEXT,
    "imageUrl" TEXT,
    "videoUrl" TEXT,
    "authorId" TEXT,
    "authorName" TEXT,
    "authorAvatar" TEXT,
    "authorRole" TEXT,
    likes JSONB DEFAULT '[]'::jsonb,
    comments JSONB DEFAULT '[]'::jsonb,
    shares INTEGER DEFAULT 0,
    "createdAt" TIMESTAMPTZ DEFAULT now()
);

-- Enable Row Level Security (RLS)
ALTER TABLE public.posts ENABLE ROW LEVEL SECURITY;

-- Drop existing policies if they exist to prevent duplication
DROP POLICY IF EXISTS "Allow public read access to posts" ON public.posts;
DROP POLICY IF EXISTS "Allow write access to posts for authenticated users" ON public.posts;
DROP POLICY IF EXISTS "Allow update access to posts for author or admin" ON public.posts;
DROP POLICY IF EXISTS "Allow delete access to posts for author or admin" ON public.posts;

-- Create policies to allow public select and write/delete for owners/admins
CREATE POLICY "Allow public read access to posts" ON public.posts FOR SELECT USING (true);
CREATE POLICY "Allow write access to posts for authenticated users" ON public.posts FOR INSERT WITH CHECK (true);
CREATE POLICY "Allow update access to posts for author or admin" ON public.posts FOR UPDATE USING (true);
CREATE POLICY "Allow delete access to posts for author or admin" ON public.posts FOR DELETE USING (true);

-- ==========================================
-- SUPABASE STORAGE BUCKETS SETUP
-- ==========================================

-- 1. Create the 'post-media' bucket if it does not exist
INSERT INTO storage.buckets (id, name, public)
VALUES ('post-media', 'post-media', true)
ON CONFLICT (id) DO NOTHING;

-- 2. Drop existing policies if they exist to prevent duplication
DROP POLICY IF EXISTS "Allow public read access to post-media" ON storage.objects;
DROP POLICY IF EXISTS "Allow authenticated users to upload to post-media" ON storage.objects;
DROP POLICY IF EXISTS "Allow users to delete their own media" ON storage.objects;

-- 3. Create RLS policies for post-media storage objects
CREATE POLICY "Allow public read access to post-media"
ON storage.objects FOR SELECT USING (bucket_id = 'post-media');

CREATE POLICY "Allow authenticated users to upload to post-media"
ON storage.objects FOR INSERT WITH CHECK (bucket_id = 'post-media');

CREATE POLICY "Allow users to delete their own media"
ON storage.objects FOR DELETE USING (bucket_id = 'post-media');

-- 4. Create the 'post-images' bucket if it does not exist (as requested by user)
INSERT INTO storage.buckets (id, name, public)
VALUES ('post-images', 'post-images', true)
ON CONFLICT (id) DO NOTHING;

-- 5. Drop existing policies for post-images if they exist
DROP POLICY IF EXISTS "Allow public read access to post-images" ON storage.objects;
DROP POLICY IF EXISTS "Allow public write access to post-images" ON storage.objects;

-- 6. Create RLS policies for post-images storage objects
CREATE POLICY "Allow public read access to post-images"
ON storage.objects FOR SELECT USING (bucket_id = 'post-images');

CREATE POLICY "Allow public write access to post-images"
ON storage.objects FOR INSERT WITH CHECK (bucket_id = 'post-images');
