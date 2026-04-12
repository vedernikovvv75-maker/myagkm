-- Удаление дубликатов по link (оставляем строку с меньшим id) перед созданием UNIQUE по link.
-- Запускается один раз при применении схемы; при отсутствии дубликатов ничего не удаляет.
DELETE FROM events a
USING events b
WHERE a.link IS NOT NULL
  AND b.link IS NOT NULL
  AND a.link = b.link
  AND a.id > b.id;
