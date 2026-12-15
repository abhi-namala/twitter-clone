import os, re, time, random
from datetime import datetime, timezone
from sqlalchemy import text
from markupsafe import escape, Markup
from flask import (Flask, send_from_directory, request, render_template_string,
                   session, redirect, flash)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config.from_object("project.config.Config")
db = SQLAlchemy(app)
PAGE_SIZE = 20


def new_id():                       # ~72-bit snowflake, fits BIGINT
    return (int(time.time() * 1000) << 20) | random.getrandbits(20)


def hue(name):                      # stable per-user accent hue
    return (sum(map(ord, name or "?")) * 47) % 360


def fmt(dt):
    return dt.strftime("%b %-d, %Y · %H:%M") if dt else ""


class User(db.Model):
    __tablename__ = "users"
    id_users = db.Column(db.BigInteger, primary_key=True)
    username = db.Column(db.Text, unique=True, nullable=False)


class Tweet(db.Model):
    __tablename__ = "tweets"
    id_tweets  = db.Column(db.BigInteger, primary_key=True)
    id_users   = db.Column(db.BigInteger, db.ForeignKey("users.id_users"))
    created_at = db.Column(db.DateTime(timezone=True))
    content    = db.Column(db.Text)


class Credential(db.Model):
    __tablename__ = "credentials"
    id_users = db.Column(db.BigInteger, db.ForeignKey("users.id_users"), primary_key=True)
    password = db.Column(db.Text, nullable=False)


# ----------------------------------------------------------------- layout ---
HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }} · Chirp</title>
<style>
*,*::before,*::after{box-sizing:border-box}
:root{
  color-scheme:light dark;
  --bg:#0d1117;--panel:#161b22;--panel2:#1b2230;--line:#262d38;
  --fg:#e6edf3;--dim:#8b949e;--accent:#4493f8;--hl:rgba(255,214,102,.30);
  --radius:14px;--shadow:0 1px 2px rgba(0,0,0,.35);
}
@media (prefers-color-scheme:light){
  :root{--bg:#f6f8fa;--panel:#fff;--panel2:#eef1f4;--line:#e2e7ec;--fg:#1f2328;
        --dim:#656d76;--accent:#0969da;--hl:rgba(255,214,102,.55);
        --shadow:0 1px 2px rgba(31,35,40,.07);}
}
body{margin:0;background:var(--bg);color:var(--fg);
  font:16px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  -webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.topbar{position:sticky;top:0;z-index:10;display:flex;align-items:center;gap:16px;
  padding:10px 20px;background:var(--bg);border-bottom:1px solid var(--line)}
@supports (backdrop-filter:blur(1px)){
  .topbar{background:color-mix(in srgb,var(--bg) 82%,transparent);
          backdrop-filter:saturate(1.6) blur(12px)}
}
.brand{font-weight:700;font-size:18px;letter-spacing:-.02em;color:var(--fg)}
.brand:hover{text-decoration:none}
.topbar nav{display:flex;gap:2px;margin-left:auto;flex-wrap:wrap}
.topbar nav a{padding:6px 12px;border-radius:999px;color:var(--dim);font-size:14.5px;font-weight:500}
.topbar nav a:hover{background:var(--panel2);color:var(--fg);text-decoration:none}
.topbar nav a.cta{background:var(--accent);color:#fff}
.topbar nav a.cta:hover{filter:brightness(1.1);color:#fff}
.container{max-width:680px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:20px;margin:0 0 16px;letter-spacing:-.01em}
.flash{margin:0 0 14px;padding:10px 14px;border-radius:10px;background:var(--panel);
  border:1px solid var(--line);border-left:3px solid #e5534b;font-size:14.5px}
.tweet{display:flex;gap:12px;padding:14px 16px;margin-bottom:10px;background:var(--panel);
  border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);
  transition:border-color .15s,transform .15s}
.tweet:hover{border-color:var(--accent);transform:translateY(-1px)}
.avatar{flex:0 0 40px;width:40px;height:40px;border-radius:50%;display:grid;place-items:center;
  font-weight:700;font-size:16px;color:#fff;
  background:linear-gradient(135deg,hsl(var(--h) 68% 50%),hsl(calc(var(--h) + 45) 68% 40%))}
.body{flex:1;min-width:0}
.meta{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:14px;margin-bottom:3px}
.user{font-weight:650}
.time{color:var(--dim)}
.chip{font-size:11.5px;color:var(--dim);background:var(--panel2);border-radius:999px;padding:2px 8px}
.content{overflow-wrap:anywhere;white-space:pre-wrap}
mark{background:var(--hl);color:inherit;border-radius:4px;padding:0 2px}
.empty{color:var(--dim);text-align:center;padding:32px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);
  padding:18px;box-shadow:var(--shadow)}
form.card{display:flex;flex-direction:column;gap:12px}
label{display:flex;flex-direction:column;gap:6px;font-size:13.5px;font-weight:600;color:var(--dim)}
input,textarea{width:100%;padding:10px 12px;font:inherit;font-size:15px;color:var(--fg);
  background:var(--bg);border:1px solid var(--line);border-radius:10px;outline:none}
input:focus,textarea:focus{border-color:var(--accent);
  box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 22%,transparent)}
textarea{resize:vertical;min-height:110px}
.btn{display:inline-flex;align-items:center;gap:6px;padding:9px 16px;border:1px solid var(--line);
  border-radius:999px;font:inherit;font-size:14.5px;font-weight:600;color:var(--fg);
  background:var(--panel2);cursor:pointer}
.btn:hover{text-decoration:none;border-color:var(--accent);color:var(--accent)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.primary:hover{color:#fff;filter:brightness(1.08)}
.searchbar{display:flex;gap:8px;margin-bottom:18px}
.searchbar input{flex:1}
.pager{display:flex;justify-content:space-between;gap:10px;margin-top:18px}
.muted{color:var(--dim);font-size:14.5px}
.foot{max-width:680px;margin:0 auto;padding:0 16px 40px;color:var(--dim);font-size:13px}
@media (max-width:520px){
  .topbar{padding:10px 12px;gap:10px}
  .brand{font-size:16px}
  .topbar nav a{padding:6px 9px;font-size:13.5px}
}
</style>
</head>
<body>
<header class="topbar">
  <a class="brand" href="/">Chirp</a>
  <nav>
    <a href="/">Home</a>
    <a href="/search">Search</a>
    {% if session.get('id_users') %}
      <a class="cta" href="/create_message">New message</a>
      <a href="/logout">Log out</a>
    {% else %}
      <a href="/login">Log in</a>
      <a class="cta" href="/create_account">Sign up</a>
    {% endif %}
  </nav>
</header>
<main class="container">
{% for m in get_flashed_messages() %}<div class="flash">{{ m }}</div>{% endfor %}
"""

FOOT = """
</main>
<footer class="foot">Chirp — a tiny Flask + Postgres demo</footer>
</body>
</html>"""


def render(title, body, **kw):
    return render_template_string(HEAD + body + FOOT, title=title, **kw)


HOME = """
<h1>Latest</h1>
{% for t in tweets %}
<article class="tweet">
  <div class="avatar" style="--h:{{ t.hue }}">{{ t.initial }}</div>
  <div class="body">
    <div class="meta"><span class="user">{{ t.username }}</span><span class="time">· {{ t.created_at }}</span></div>
    <div class="content">{{ t.content }}</div>
  </div>
</article>
{% else %}
<p class="empty">Nothing here yet. <a href="/create_message">Post the first message.</a></p>
{% endfor %}
{% if page > 0 or has_more %}
<div class="pager">
  {% if page > 0 %}<a class="btn" href="/?page={{ page - 1 }}">← Newer</a>{% else %}<span></span>{% endif %}
  {% if has_more %}<a class="btn" href="/?page={{ page + 1 }}">Older →</a>{% endif %}
</div>
{% endif %}
"""

LOGIN = """
<h1>Log in</h1>
<form class="card" method="post">
  <label>Username<input name="username" autofocus autocomplete="username" required></label>
  <label>Password<input type="password" name="password" autocomplete="current-password" required></label>
  <button class="btn primary">Log in</button>
</form>
<p class="muted">No account? <a href="/create_account">Create one</a>.</p>
"""

CREATE_ACCOUNT = """
<h1>Create account</h1>
<form class="card" method="post">
  <label>Username<input name="username" autofocus autocomplete="username" required></label>
  <label>Password<input type="password" name="password" autocomplete="new-password" required></label>
  <label>Repeat password<input type="password" name="password2" autocomplete="new-password" required></label>
  <button class="btn primary">Create</button>
</form>
<p class="muted">Already registered? <a href="/login">Log in</a>.</p>
"""

CREATE_MESSAGE = """
<h1>New message</h1>
<form class="card" method="post">
  <textarea name="content" rows="5" placeholder="What's on your mind?" autofocus required></textarea>
  <button class="btn primary">Post</button>
</form>
"""

UPLOAD = """
<h1>Upload</h1>
<form class="card" method="post" enctype="multipart/form-data">
  <label>File<input type="file" name="file" required></label>
  <button class="btn primary">Upload</button>
</form>
"""

HL_OPEN, HL_CLOSE = "[[HL]]", "[[/HL]]"

SEARCH_SQL = """
SELECT t.id_tweets, t.created_at, u.username,
       ts_rank(t.content_tsv, q) AS rank,
       ts_headline('english', t.content, q,
                   'StartSel=%s, StopSel=%s, MaxFragments=2, MinWords=5, MaxWords=25'
       ) AS snippet
FROM tweets t
JOIN users u ON u.id_users = t.id_users,
     websearch_to_tsquery('english', :q) q
WHERE t.content_tsv @@ q
ORDER BY rank DESC, t.created_at DESC, t.id_tweets DESC
LIMIT :lim OFFSET :off
""" % (HL_OPEN, HL_CLOSE)

SEARCH = """
<h1>Search</h1>
<form class="searchbar" method="get">
  <input name="q" value="{{ q }}" placeholder="Search messages…" autofocus>
  <button class="btn primary">Search</button>
</form>
{% if q %}
{% for r in results %}
<article class="tweet">
  <div class="avatar" style="--h:{{ r.hue }}">{{ r.initial }}</div>
  <div class="body">
    <div class="meta"><span class="user">{{ r.username }}</span><span class="time">· {{ r.created_at }}</span>
      <span class="chip">rank {{ '%.4f'|format(r.rank) }}</span></div>
    <div class="content">{{ r.snippet }}</div>
  </div>
</article>
{% else %}
<p class="empty">No matches for &ldquo;{{ q }}&rdquo;.{% if suggestion %}
  Did you mean <a href="/search?q={{ suggestion|urlencode }}">{{ suggestion }}</a>?{% endif %}</p>
{% endfor %}
{% if page > 0 or has_more %}
<div class="pager">
  {% if page > 0 %}<a class="btn" href="/search?q={{ q|urlencode }}&page={{ page - 1 }}">← Previous</a>{% else %}<span></span>{% endif %}
  {% if has_more %}<a class="btn" href="/search?q={{ q|urlencode }}&page={{ page + 1 }}">Next →</a>{% endif %}
</div>
{% endif %}
{% endif %}
"""


# ----------------------------------------------------------- spellcheck ---
# pg_trgm distance == 1 - similarity().  KNN via gist_trgm_ops avoids the
# %-operator trigram-size gymnastics and works for words down to 3 chars.
MAX_DIST = 0.6
TOKEN_RE = re.compile(r"(\W+)")

_WORD_STATS = text("""
SELECT to_tsvector('english', :w) = ''::tsvector AS is_stop,
       EXISTS (SELECT 1 FROM tweets
               WHERE content_tsv @@ plainto_tsquery('english', :w)) AS known""")

_NEAREST_WORD = text("""
SELECT word, word <-> :w AS dist
FROM word_lexicon
ORDER BY word <-> :w
LIMIT 1""")


def _fix_token(tok):
    w = tok.lower()
    if len(w) < 3:
        return None
    is_stop, known = db.session.execute(_WORD_STATS, {"w": w}).one()
    if is_stop or known:            # stopword, or already matches the corpus
        return None
    row = db.session.execute(_NEAREST_WORD, {"w": w}).first()
    if row is None or row.dist > MAX_DIST or row.word == w:
        return None
    return row.word


def spell_suggest(q):
    parts, changed = TOKEN_RE.split(q), False
    for i, p in enumerate(parts):
        if p and p[0].isalnum():
            repl = _fix_token(p)
            if repl:
                parts[i], changed = repl, True
    return "".join(parts) if changed else None


# ------------------------------------------------------------------ routes ---
@app.route("/")
def hello_world():
    page = max(0, request.args.get("page", 0, type=int))
    rows = (db.session.query(Tweet, User.username)
            .join(User, User.id_users == Tweet.id_users)
            .order_by(Tweet.created_at.desc())          # uses idx_created
            .limit(PAGE_SIZE + 1).offset(page * PAGE_SIZE).all())
    has_more = len(rows) > PAGE_SIZE
    tweets = [{"username": u, "created_at": fmt(t.created_at), "content": t.content,
               "hue": hue(u), "initial": (u or "?")[:1].upper()}
              for t, u in rows[:PAGE_SIZE]]
    return render("Home", HOME, tweets=tweets, page=page, has_more=has_more)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(username=request.form.get("username", "")).first()
        c = u and Credential.query.get(u.id_users)
        if not c or not check_password_hash(c.password, request.form.get("password", "")):
            flash("Incorrect username or password")
        else:
            session["id_users"], session["username"] = u.id_users, u.username
            return redirect("/")
    return render("Log in", LOGIN)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


@app.route("/create_account", methods=["GET", "POST"])
def create_account():
    if request.method == "POST":
        u, p1, p2 = (request.form.get(k, "").strip() for k in ("username","password","password2"))
        if not u:            flash("Username required")
        elif p1 != p2:       flash("Passwords do not match")
        elif User.query.filter_by(username=u).first(): flash("Username already taken")
        else:
            uid = new_id()
            db.session.add(User(id_users=uid, username=u))
            db.session.flush()
            db.session.add(Credential(id_users=uid, password=generate_password_hash(p1)))
            db.session.commit()
            return redirect("/login")
    return render("Create account", CREATE_ACCOUNT)


@app.route("/create_message", methods=["GET", "POST"])
def create_message():
    if "id_users" not in session:
        return redirect("/login")
    if request.method == "POST":
        body = request.form.get("content", "").strip()
        if body:
            db.session.add(Tweet(id_tweets=new_id(), id_users=session["id_users"],
                                 created_at=datetime.now(timezone.utc), content=body))
            db.session.commit()
            return redirect("/")
        flash("Message cannot be empty")
    return render("New message", CREATE_MESSAGE)


@app.route("/static/<path:filename>")
def staticfiles(filename):
    return send_from_directory(app.config["STATIC_FOLDER"], filename)


@app.route("/media/<path:filename>")
def mediafiles(filename):
    return send_from_directory(app.config["MEDIA_FOLDER"], filename)


@app.route("/upload", methods=["GET", "POST"])
def upload_file():
    if request.method == "POST" and "file" in request.files:
        f = request.files["file"]
        if f.filename:
            name = secure_filename(f.filename)
            f.save(os.path.join(app.config["MEDIA_FOLDER"], name))
            flash("Uploaded " + name)
            return redirect("/upload")
    return render("Upload", UPLOAD)


@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    page = max(0, request.args.get("page", 0, type=int))
    results, has_more = [], False
    if q:
        rows = db.session.execute(
            text(SEARCH_SQL),
            {"q": q, "lim": PAGE_SIZE + 1, "off": page * PAGE_SIZE},
        ).all()
        has_more = len(rows) > PAGE_SIZE
        results = [{
            "username": r.username,
            "created_at": fmt(r.created_at),
            "rank": float(r.rank),
            "hue": hue(r.username),
            "initial": (r.username or "?")[:1].upper(),
            # escape first, then swap sentinels for <mark> so user text can't inject HTML
            "snippet": Markup(
                str(escape(r.snippet))
                .replace(HL_OPEN, "<mark>").replace(HL_CLOSE, "</mark>")
            ),
        } for r in rows[:PAGE_SIZE]]
    # Only pay for suggestions on a zero-result first page.
    suggestion = spell_suggest(q) if (q and page == 0 and not results) else None
    return render("Search", SEARCH, q=q, results=results, page=page,
                  has_more=has_more, suggestion=suggestion)

