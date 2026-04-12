-- Один ряд на пару (user_id, event_id) для upsert при нажатии кнопок напоминания.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'user_event_reminders_user_event_key'
  ) THEN
    ALTER TABLE user_event_reminders
      ADD CONSTRAINT user_event_reminders_user_event_key UNIQUE (user_id, event_id);
  END IF;
END $$;
