#!/bin/bash
set -euo pipefail
REPO=${REPO:-$HOME/twitter-clone}
SRC=${SRC_COMPOSE:-$HOME/twitter_postgres_indexes/docker-compose.yml}
C=docker-compose.yml; DB=hello_flask_dev
TWEET_LIMIT=${TWEET_LIMIT:-2000000}; USER_LIMIT=${USER_LIMIT:-5000000}
cd "$REPO"
docker compose -f "$C" up -d db
until docker compose -f "$C" exec -T db pg_isready -U hello_flask -q; do sleep 1; done
echo "Loading dev ($TWEET_LIMIT tweets / $USER_LIMIT users) into $DB ..."
{
cat <<'SQL'
BEGIN; SET DateStyle='ISO, MDY'; DROP INDEX IF EXISTS idx_content_rum;
CREATE TEMP TABLE stage_users(id_users BIGINT, username TEXT, priority INT);
CREATE TEMP TABLE stage_tweets(id_tweets BIGINT, id_users BIGINT, created_at TIMESTAMPTZ, content TEXT);
SQL
docker compose -f "$SRC" exec -T pg_normalized_batch psql -X -qAt -v ON_ERROR_STOP=1 -U postgres \
  -v tweet_limit="$TWEET_LIMIT" -v user_limit="$USER_LIMIT" <<'SQL'
SET DateStyle='ISO, MDY';
CREATE TEMP TABLE st AS SELECT id_tweets,id_users,created_at,text FROM tweets
 WHERE id_tweets>0 AND id_users>0 AND text IS NOT NULL AND created_at IS NOT NULL LIMIT :tweet_limit;
CREATE TEMP TABLE nu AS SELECT DISTINCT id_users FROM st;
SELECT 'COPY stage_users (id_users, username, priority) FROM STDIN;';
COPY (SELECT u.id_users,u.screen_name,0 FROM users u JOIN nu n USING (id_users)
       WHERE u.screen_name IS NOT NULL ORDER BY u.id_users) TO STDOUT;
SELECT chr(92)||'.';
SELECT 'COPY stage_users (id_users, username, priority) FROM STDIN;';
COPY (SELECT id_users,screen_name,1 FROM users
       WHERE id_users>0 AND screen_name IS NOT NULL LIMIT :user_limit) TO STDOUT;
SELECT chr(92)||'.';
SELECT 'COPY stage_tweets (id_tweets, id_users, created_at, content) FROM STDIN;';
COPY st TO STDOUT;
SELECT chr(92)||'.';
SQL
cat <<'SQL'
INSERT INTO users (id_users,username) SELECT id_users,username FROM stage_users
 ORDER BY priority ON CONFLICT DO NOTHING;
INSERT INTO tweets (id_tweets,id_users,created_at,content)
 SELECT t.id_tweets,t.id_users,t.created_at,t.content FROM stage_tweets t
 JOIN users u USING (id_users) ON CONFLICT DO NOTHING;
COMMIT;
CREATE INDEX idx_content_rum ON tweets USING rum (content_tsv);
INSERT INTO word_lexicon (word)
SELECT DISTINCT w FROM tweets,
       LATERAL unnest(regexp_split_to_array(lower(content), '[^a-z0-9]+')) AS w
WHERE length(w) >= 3
ON CONFLICT DO NOTHING;
ANALYZE word_lexicon;
ANALYZE users; ANALYZE tweets;
SELECT (SELECT count(*) FROM users) users, (SELECT count(*) FROM tweets) tweets;
SQL
} | docker compose -f "$C" exec -T db psql -X -U hello_flask -d "$DB" -v ON_ERROR_STOP=1
