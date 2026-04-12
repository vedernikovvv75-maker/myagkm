-- Поля для афиши по AFISHA_RULES
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'events' AND column_name = 'is_pushkin_card') THEN
        ALTER TABLE events ADD COLUMN is_pushkin_card BOOLEAN DEFAULT FALSE;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'events' AND column_name = 'is_near_weekend') THEN
        ALTER TABLE events ADD COLUMN is_near_weekend BOOLEAN DEFAULT FALSE;
    END IF;
END $$;
