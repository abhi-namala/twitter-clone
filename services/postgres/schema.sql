CREATE EXTENSION rum;
CREATE EXTENSION pg_trgm;

CREATE TABLE users (
    id_users BIGINT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE 
);

CREATE TABLE tweets (
    id_tweets BIGINT PRIMARY KEY,
    id_users BIGINT REFERENCES users(id_users),
    created_at TIMESTAMPTZ,
    content TEXT,
    content_tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(content, ''))) STORED
);

CREATE TABLE credentials (
    id_users BIGINT PRIMARY KEY REFERENCES users(id_users),
    password TEXT NOT NULL
);

CREATE TABLE word_lexicon (word TEXT PRIMARY KEY);

CREATE INDEX idx_word_lexicon_trgm ON word_lexicon USING gist (word gist_trgm_ops);
CREATE INDEX idx_username on users(username);
CREATE INDEX idx_created on tweets(created_at DESC);
CREATE INDEX idx_user on tweets(id_users);
CREATE INDEX idx_content_rum ON tweets USING rum (content_tsv rum_tsvector_ops);
