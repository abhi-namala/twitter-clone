# twitter-clone

Flask + Postgres + Nginx, Dockerized. CRUD Twitter clone built on the CS40 Instagram tech stack.

## Stack
Flask · Jinja2 · PostgreSQL 16 (RUM, pg_trgm, unaccent) · Nginx (reverse proxy + static) · Docker Compose.

## Quickstart
```bash
git clone https://github.com/abhi-namala/twitter-clone && cd twitter-clone
docker compose -f docker-compose.dev.yml up -d --build   # dev: web :5000
docker compose -f docker-compose.prod.yml up -d --build  # prod: nginx :80
docker compose exec web python load_data.py              # seed (2 tables ≥1M rows)
```
DB lives in a named volume, so `down` preserves data. Schema auto-applies from `services/web/db/schema.sql` on startup; all indexes (UNIQUE on `user.username`, btree on `message.created_at DESC`, RUM on `to_tsvector(body)`) are declared there.

## Routes
| Path | Auth | Notes |
|---|---|---|
| `/` | any | 20 newest messages, paginated, JOIN user |
| `/register` | out | double-password, UNIQUE-violation guard |
| `/login` | out | signed cookie, 302 → `/` |
| `/logout` | in | clears cookie |
| `/create_message` | in | inserts body + user_id + `now()` |
| `/search` | any | RUM FTS, ranked, term highlighting, trigram spellcheck |

All queries are parameterized (`%s`) — no string interpolation into SQL.

## CI
GitHub Actions builds both compose files, brings containers up, and fails on any non-200 from the web service.

## Grading demo
Run prod on port 80; every route must return 200 and render <~200ms against the 1M-row seed.

