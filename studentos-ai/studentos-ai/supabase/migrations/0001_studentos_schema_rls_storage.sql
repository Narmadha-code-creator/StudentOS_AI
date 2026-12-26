-- StudentOS AI — Supabase PostgreSQL, pgvector, RLS & Private Storage Setup
-- Run in Supabase Dashboard -> SQL Editor (safe and idempotent where possible).

-- 1. Enable required extensions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Enable Row Level Security on all user-owned tables
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'student_profiles', 'user_preferences', 'user_roles', 'notifications',
        'consent_records', 'usage_events', 'learning_activity', 'progress_snapshots',
        'student_achievements', 'documents', 'document_chunks', 'processing_jobs',
        'conversations', 'messages', 'quizzes', 'quiz_attempts',
        'code_submissions', 'coding_attempts', 'student_course_progress',
        'coding_bookmarks', 'coding_streaks', 'ai_code_reviews',
        'assessment_attempts', 'student_skills', 'learning_roadmaps',
        'roadmap_tasks', 'roadmap_progress', 'mentor_conversations',
        'student_projects', 'project_files', 'project_reviews',
        'aptitude_attempts', 'mock_interviews', 'resumes', 'saved_internships',
        'portfolios', 'portfolio_projects', 'portfolio_certificates',
        'portfolio_experiences', 'portfolio_skills'
    ] LOOP
        IF to_regclass('public.' || tbl) IS NOT NULL THEN
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', tbl);
            EXECUTE format('DROP POLICY IF EXISTS owner_select ON public.%I', tbl);
            EXECUTE format('DROP POLICY IF EXISTS owner_insert ON public.%I', tbl);
            EXECUTE format('DROP POLICY IF EXISTS owner_update ON public.%I', tbl);
            EXECUTE format('DROP POLICY IF EXISTS owner_delete ON public.%I', tbl);
            EXECUTE format(
                'CREATE POLICY owner_select ON public.%I FOR SELECT USING (auth.uid()::text = user_id)', tbl
            );
            EXECUTE format(
                'CREATE POLICY owner_insert ON public.%I FOR INSERT WITH CHECK (auth.uid()::text = user_id)', tbl
            );
            EXECUTE format(
                'CREATE POLICY owner_update ON public.%I FOR UPDATE USING (auth.uid()::text = user_id) WITH CHECK (auth.uid()::text = user_id)', tbl
            );
            EXECUTE format(
                'CREATE POLICY owner_delete ON public.%I FOR DELETE USING (auth.uid()::text = user_id)', tbl
            );
        END IF;
    END LOOP;
END $$;

-- 3. Restrict hidden coding test cases strictly away from direct browser reads
DO $$
BEGIN
    IF to_regclass('public.test_cases') IS NOT NULL THEN
        ALTER TABLE public.test_cases ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS public_sample_cases_only ON public.test_cases;
        CREATE POLICY public_sample_cases_only
            ON public.test_cases FOR SELECT
            USING (is_hidden = false);
    END IF;
END $$;

-- 4. Allow public read of explicitly published portfolios only
DO $$
BEGIN
    IF to_regclass('public.portfolios') IS NOT NULL THEN
        DROP POLICY IF EXISTS public_published_portfolio_read ON public.portfolios;
        CREATE POLICY public_published_portfolio_read
            ON public.portfolios FOR SELECT
            USING (is_public = true OR auth.uid()::text = user_id);
    END IF;
END $$;

-- 5. Optional pgvector column for high-performance semantic search in document_chunks
-- Adjust vector(1536) to match EMBEDDING_DIMENSIONS if using a different embedding model.
DO $$
BEGIN
    IF to_regclass('public.document_chunks') IS NOT NULL THEN
        ALTER TABLE public.document_chunks
            ADD COLUMN IF NOT EXISTS embedding_vec vector(1536);
        CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw
            ON public.document_chunks USING hnsw (embedding_vec vector_cosine_ops);
    END IF;
END $$;

-- 6. Create private Supabase Storage buckets
INSERT INTO storage.buckets (id, name, public)
VALUES
    ('student-documents', 'student-documents', false),
    ('project-files', 'project-files', false),
    ('profile-images', 'profile-images', false),
    ('certificates', 'certificates', false)
ON CONFLICT (id) DO UPDATE SET public = false;

-- 7. Storage object ownership policies (paths are prefixed by <user_uuid>/<random>.<ext>)
DROP POLICY IF EXISTS student_storage_select ON storage.objects;
DROP POLICY IF EXISTS student_storage_insert ON storage.objects;
DROP POLICY IF EXISTS student_storage_delete ON storage.objects;

CREATE POLICY student_storage_select ON storage.objects
    FOR SELECT USING (
        bucket_id IN ('student-documents', 'project-files', 'profile-images', 'certificates')
        AND auth.uid()::text = (storage.foldername(name))[1]
    );

CREATE POLICY student_storage_insert ON storage.objects
    FOR INSERT WITH CHECK (
        bucket_id IN ('student-documents', 'project-files', 'profile-images', 'certificates')
        AND auth.uid()::text = (storage.foldername(name))[1]
    );

CREATE POLICY student_storage_delete ON storage.objects
    FOR DELETE USING (
        bucket_id IN ('student-documents', 'project-files', 'profile-images', 'certificates')
        AND auth.uid()::text = (storage.foldername(name))[1]
    );

-- 8. Auto-provision student profile when a new Supabase Auth user signs up (optional DB trigger)
CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER AS $$
BEGIN
    IF to_regclass('public.student_profiles') IS NOT NULL THEN
        INSERT INTO public.student_profiles (id, user_id, email, full_name, preferred_language, created_at, updated_at)
        VALUES (
            gen_random_uuid()::text,
            NEW.id::text,
            COALESCE(NEW.email, ''),
            COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(COALESCE(NEW.email, 'student'), '@', 1)),
            'en',
            NOW(),
            NOW()
        )
        ON CONFLICT (user_id) DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_auth_user();
