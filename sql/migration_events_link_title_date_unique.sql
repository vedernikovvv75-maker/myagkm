-- Один tpost-URL даёт несколько событий (разные дата/время/название).
-- Заменяем уникальность по link на составной ключ для upsert при парсинге.
DROP INDEX IF EXISTS events_link_unique;
CREATE UNIQUE INDEX IF NOT EXISTS events_link_title_date_unique
  ON events(link, title, start_date, time_info) WHERE link IS NOT NULL;
