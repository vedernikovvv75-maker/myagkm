-- Таблица пользователей (лидов)
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    tg_id BIGINT UNIQUE NOT NULL,
    username TEXT,
    first_name TEXT,
    joined_at TIMESTAMP DEFAULT NOW(),
    last_activity TIMESTAMP DEFAULT NOW(),
    progress_index INTEGER DEFAULT 0,
    segment TEXT DEFAULT 'cold' CHECK (segment IN ('cold', 'warm', 'hot', 'regular')),
    reminders_enabled BOOLEAN DEFAULT FALSE,
    reminder_time TIME DEFAULT '10:00',
    quiz_score INTEGER DEFAULT 0,
    memory_score INTEGER DEFAULT 0,
    feedback_skipped BOOLEAN DEFAULT FALSE
);

-- Таблица событий взаимодействия
CREATE TABLE IF NOT EXISTS interactions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    interaction_type TEXT NOT NULL,
    content_id INTEGER,
    created_at TIMESTAMP DEFAULT NOW(),
    metadata JSONB
);

CREATE INDEX IF NOT EXISTS idx_interactions_user_created ON interactions(user_id, created_at DESC);

-- Таблица запланированных постов
CREATE TABLE IF NOT EXISTS scheduled_posts (
    id BIGSERIAL PRIMARY KEY,
    segment TEXT,
    post_type TEXT NOT NULL,
    content_id INTEGER,
    send_at TIMESTAMP NOT NULL,
    sent BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_scheduled_posts_send_at ON scheduled_posts(send_at) WHERE sent = FALSE;

-- Квизы
CREATE TABLE IF NOT EXISTS quizzes (
    id BIGSERIAL PRIMARY KEY,
    question TEXT NOT NULL,
    options JSONB NOT NULL,
    explanation TEXT,
    image_url TEXT,
    related_exhibition TEXT
);

-- Memory-игры
CREATE TABLE IF NOT EXISTS memory_games (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    cards JSONB NOT NULL,
    difficulty INTEGER DEFAULT 1,
    exhibition_id INTEGER
);

-- Отзывы
CREATE TABLE IF NOT EXISTS reviews (
    id BIGSERIAL PRIMARY KEY,
    text TEXT NOT NULL,
    author TEXT DEFAULT 'Посетитель',
    rating INTEGER CHECK (rating >= 1 AND rating <= 5),
    tags TEXT[] DEFAULT '{}',
    exhibition_id INTEGER
);

-- Здания музея
CREATE TABLE IF NOT EXISTS buildings (
    id SMALLSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    name_full TEXT,
    address TEXT NOT NULL,
    slug TEXT UNIQUE
);

CREATE INDEX IF NOT EXISTS idx_buildings_slug ON buildings(slug);

-- Расписание по дням (0=вс, 1=пн, ..., 6=сб)
CREATE TABLE IF NOT EXISTS opening_hours (
    id SMALLSERIAL PRIMARY KEY,
    building_id SMALLINT NOT NULL REFERENCES buildings(id) ON DELETE CASCADE,
    day_of_week SMALLINT NOT NULL,
    open_time TIME,
    close_time TIME,
    is_closed BOOLEAN DEFAULT FALSE,
    UNIQUE(building_id, day_of_week)
);

CREATE INDEX IF NOT EXISTS idx_opening_hours_building ON opening_hours(building_id);

-- Мероприятия (афиша)
CREATE TABLE IF NOT EXISTS events (
    id BIGSERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    start_date DATE,
    end_date DATE,
    time_info TEXT,
    price TEXT,
    link TEXT,
    image TEXT,
    is_actual BOOLEAN DEFAULT TRUE,
    building_id SMALLINT REFERENCES buildings(id),
    event_type TEXT DEFAULT 'event',
    age_rating TEXT,
    ticket_url TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Напоминания о мероприятиях
CREATE TABLE IF NOT EXISTS user_event_reminders (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_id BIGINT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    remind_1d BOOLEAN DEFAULT FALSE,
    remind_3h BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_event_reminders_event ON user_event_reminders(event_id);

-- Кэш ответов YandexGPT
CREATE TABLE IF NOT EXISTS ai_responses (
    id BIGSERIAL PRIMARY KEY,
    query_hash TEXT UNIQUE NOT NULL,
    query_text TEXT NOT NULL,
    response_text TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Анкеты
CREATE TABLE IF NOT EXISTS surveys (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    q1 TEXT,
    q2 TEXT,
    q3 TEXT,
    completed_at TIMESTAMP DEFAULT NOW()
);
