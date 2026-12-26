-- StudentOS AI — Cashfree Subscriptions Billing Schema, Indexes & RLS
-- Run in Supabase Dashboard -> SQL Editor AFTER tables exist (or via Alembic).

-- 1. Enable RLS on user-owned billing tables
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'user_subscriptions',
        'payment_transactions',
        'billing_invoices'
    ] LOOP
        IF to_regclass('public.' || tbl) IS NOT NULL THEN
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', tbl);
            EXECUTE format('DROP POLICY IF EXISTS owner_select ON public.%I', tbl);
            EXECUTE format('DROP POLICY IF EXISTS owner_no_direct_write ON public.%I', tbl);
            -- Users may ONLY read their own billing records; writes MUST happen via verified FastAPI backend!
            EXECUTE format(
                'CREATE POLICY owner_select ON public.%I FOR SELECT USING (auth.uid()::text = user_id)', tbl
            );
        END IF;
    END LOOP;
END $$;

-- 2. Subscription plan catalog is publicly readable (read-only for browsers)
DO $$
BEGIN
    IF to_regclass('public.subscription_plans') IS NOT NULL THEN
        ALTER TABLE public.subscription_plans ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS public_read_plans ON public.subscription_plans;
        CREATE POLICY public_read_plans
            ON public.subscription_plans FOR SELECT
            USING (is_active = true);
    END IF;
END $$;

-- 3. Webhook audit table is strictly server-only (deny all direct client reads/writes)
DO $$
BEGIN
    IF to_regclass('public.webhook_events') IS NOT NULL THEN
        ALTER TABLE public.webhook_events ENABLE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS deny_all_webhook_events ON public.webhook_events;
        CREATE POLICY deny_all_webhook_events
            ON public.webhook_events FOR ALL
            USING (false) WITH CHECK (false);
    END IF;
END $$;
