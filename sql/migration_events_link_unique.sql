-- Уникальный индекс по link для upsert при парсинге афиши (NULL не учитывается)
CREATE UNIQUE INDEX IF NOT EXISTS events_link_unique ON events(link) WHERE link IS NOT NULL;
