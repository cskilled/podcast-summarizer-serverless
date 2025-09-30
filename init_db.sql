-- Initialize Podcast Summarizer Database Schema
-- This script runs automatically when Docker container starts

-- Users table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Categories table
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Episode summaries table (with status column!)
CREATE TABLE IF NOT EXISTS episode_summaries (
    id SERIAL PRIMARY KEY,
    podcast_id BIGINT,
    podcast_index_episode_id BIGINT,
    title VARCHAR(500),
    description TEXT,
    audio_url TEXT,
    transcript_text TEXT,
    summary TEXT,
    category VARCHAR(100),
    error_message TEXT,
    key_topics TEXT[],
    duration_seconds INTEGER,
    published_date TIMESTAMP,
    processed_at TIMESTAMP,
    s3_audio_key VARCHAR(255),
    s3_transcript_key VARCHAR(255),
    status VARCHAR(50) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- User subscriptions table
CREATE TABLE IF NOT EXISTS user_subscriptions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    podcast_id VARCHAR(255) NOT NULL,
    podcast_title VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, podcast_id)
);

-- User favorite episodes table
CREATE TABLE IF NOT EXISTS user_favorite_episodes (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    episode_id VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, episode_id)
);

-- Indexes for better performance
CREATE INDEX IF NOT EXISTS idx_episode_summaries_status ON episode_summaries(status);
CREATE INDEX IF NOT EXISTS idx_episode_summaries_podcast_id ON episode_summaries(podcast_id);
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_user_id ON user_subscriptions(user_id);
CREATE INDEX IF NOT EXISTS idx_user_favorite_episodes_user_id ON user_favorite_episodes(user_id);

-- Insert demo user (password is SHA256 hash of 'password')
INSERT INTO users (email, password_hash)
VALUES ('demo@example.com', '5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8')
ON CONFLICT (email) DO NOTHING;

-- Insert categories
INSERT INTO categories (name, description) VALUES
    ('Technology', 'Technology and innovation podcasts'),
    ('Business', 'Business and entrepreneurship'),
    ('Health', 'Health and wellness'),
    ('Education', 'Educational content'),
    ('Comedy', 'Comedy and entertainment'),
    ('True Crime', 'True crime stories'),
    ('News', 'News and current events'),
    ('Sports', 'Sports and athletics'),
    ('Science', 'Science and research'),
    ('History', 'History and historical events'),
    ('Arts', 'Arts and culture'),
    ('Society & Culture', 'Society and cultural topics'),
    ('Personal Development', 'Self-improvement and personal growth'),
    ('Gaming', 'Video games and gaming'),
    ('Music', 'Music and musicians'),
    ('Fiction', 'Fictional storytelling'),
    ('Religion & Spirituality', 'Religious and spiritual topics'),
    ('Food', 'Food and cooking'),
    ('Travel', 'Travel and adventure'),
    ('Parenting', 'Parenting and family')
ON CONFLICT (name) DO NOTHING;

-- Print success message
DO $$
BEGIN
    RAISE NOTICE '✅ Database initialized successfully!';
    RAISE NOTICE '   - Tables created';
    RAISE NOTICE '   - Demo user created (demo@example.com / password)';
    RAISE NOTICE '   - Categories seeded';
END $$;