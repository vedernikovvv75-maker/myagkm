-- Сид: три здания и режим работы. day_of_week: 0=вс, 1=пн, 2=вт, 3=ср, 4=чт, 5=пт, 6=сб
INSERT INTO buildings (name, name_full, address, slug) VALUES
('Постоянные экспозиции', 'Постоянные экспозиции, пр. Красноармейский, 28', 'пр. Красноармейский, 28', 'expositions'),
('Музей военной истории', 'Музей военной истории, пр. Комсомольский, 73Б', 'пр. Комсомольский, 73Б', 'military'),
('Выставочная площадка', 'Выставочная площадка, ул. Ползунова, 39', 'ул. Ползунова, 39', 'exhibition_hall')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO opening_hours (building_id, day_of_week, open_time, close_time, is_closed) VALUES
(1, 0, '09:30', '17:30', FALSE),
(1, 1, NULL, NULL, TRUE),
(1, 2, NULL, NULL, TRUE),
(1, 3, '09:30', '17:30', FALSE),
(1, 4, '11:00', '19:00', FALSE),
(1, 5, '09:30', '17:30', FALSE),
(1, 6, '09:30', '17:30', FALSE),
(2, 0, '09:30', '17:30', FALSE),
(2, 1, NULL, NULL, TRUE),
(2, 2, NULL, NULL, TRUE),
(2, 3, '09:30', '17:30', FALSE),
(2, 4, '11:00', '19:00', FALSE),
(2, 5, '09:30', '17:30', FALSE),
(2, 6, '09:30', '17:30', FALSE),
(3, 0, '11:00', '19:00', FALSE),
(3, 1, NULL, NULL, TRUE),
(3, 2, NULL, NULL, TRUE),
(3, 3, '11:00', '19:00', FALSE),
(3, 4, '11:00', '19:00', FALSE),
(3, 5, '11:00', '19:00', FALSE),
(3, 6, '11:00', '19:00', FALSE)
ON CONFLICT (building_id, day_of_week) DO UPDATE SET
  open_time = EXCLUDED.open_time,
  close_time = EXCLUDED.close_time,
  is_closed = EXCLUDED.is_closed;
