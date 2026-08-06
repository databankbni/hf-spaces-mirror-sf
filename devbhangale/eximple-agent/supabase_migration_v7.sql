-- ══════════════════════════════════════════════════════════════════════════════
-- SUPABASE MIGRATION v7 — Room Name Unique Constraint
-- Run this in your Supabase SQL Editor
-- ══════════════════════════════════════════════════════════════════════════════

ALTER TABLE eximple_calls ADD COLUMN IF NOT EXISTS room_name TEXT UNIQUE;
