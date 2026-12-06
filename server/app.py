"""Small backend for the portfolio.

- Serves index.html, blog.html and the css/js/img folders
- POST /api/contact  : validates and saves a message, optionally emails you
- GET  /admin        : password-protected inbox of saved messages

Only the site files are served. This folder (app.py, .env, messages.db)
is never exposed.
"""
import os
import re
import secrets
import smtplib
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from email.message import EmailMessage
from pathlib import Path

from flask import (Flask, Response, abort, jsonify, render_template_string,
                   request, send_from_directory)

BASE = Path(__file__).resolve().parent
SITE = BASE.parent
DB_PATH = os.environ.get("DB_PATH", str(BASE / "messages.db"))
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "").rstrip("/")
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"

PAGES = {"index.html", "blog.html"}
FOLDERS = {"css", "js", "img"}
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20_000  # reject huge requests


# ---------- database ----------
# If DATABASE_URL is set (e.g. a PostgreSQL database on Pxxl), messages are stored
# there. Otherwise a local SQLite file is used (fine for PythonAnywhere or testing).
DATABASE_URL = os.environ.get("DATABASE_URL", "")
USE_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))
_ready = False


@contextmanager
def connection():
    if USE_PG:
        import psycopg2  # only needed when DATABASE_URL is set

        con = psycopg2.connect(DATABASE_URL, connect_timeout=10)
    else:
        con = sqlite3.connect(DB_PATH)
    try:
        with con:  # commits on success, rolls back on error
            yield con
    finally:
        con.close()


def ensure_table():
    """Create the table once. Retried later if the database was not reachable yet."""
    global _ready
    if _ready:
        return
    if USE_PG:
        sql = """CREATE TABLE IF NOT EXISTS messages (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created TIMESTAMP NOT NULL DEFAULT (now() AT TIME ZONE 'utc')
        )"""
    else:
        sql = """CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created TEXT NOT NULL DEFAULT (datetime('now'))
        )"""
    with connection() as con:
        cur = con.cursor()
        cur.execute(sql)
        cur.close()
    _ready = True


def save_message(name, email, message):
    ensure_table()
    marker = "%s" if USE_PG else "?"
    with connection() as con:
        cur = con.cursor()
        cur.execute(
            f"INSERT INTO messages (name, email, message) VALUES ({marker}, {marker}, {marker})",
            (name, email, message),
        )
        cur.close()


def list_messages(limit=200):
    ensure_table()
    marker = "%s" if USE_PG else "?"
    with connection() as con:
        cur = con.cursor()
        cur.execute(
            "SELECT name, email, message, created FROM messages "
            f"ORDER BY id DESC LIMIT {marker}",
            (limit,),
        )
        rows = cur.fetchall()
        cur.close()
    return [
        {"name": r[0], "email": r[1], "message": r[2], "created": str(r[3])[:19]}
        for r in rows
    ]


try:
    ensure_table()
except Exception as exc:  # database not reachable yet; we retry on the first request
    print("Database not ready yet:", exc)


# ---------- helpers ----------
_hits = defaultdict(deque)


def too_many(ip, limit=5, window=600):
    """Allow `limit` messages per IP every `window` seconds."""
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


def client_ip():
    if TRUST_PROXY:
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.remote_addr or "unknown"


def send_email(name, email, message):
    """Email a copy to you. Does nothing if SMTP is not configured."""
    host = os.environ.get("SMTP_HOST")
    to = os.environ.get("NOTIFY_EMAIL")
    if not (host and to):
        return
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    port = int(os.environ.get("SMTP_PORT", "587"))
    msg = EmailMessage()
    msg["Subject"] = f"Portfolio message from {name}"
    msg["From"] = user or to
    msg["To"] = to
    msg["Reply-To"] = email
    msg.set_content(f"From: {name} <{email}>\n\n{message}")
    try:
        with smtplib.SMTP(host, port, timeout=15) as s:
            s.starttls()
            if user and password:
                s.login(user, password)
            s.send_message(msg)
    except Exception as exc:  # message is already saved, so just log it
        app.logger.warning("Email notification failed: %s", exc)


@app.after_request
def cors(resp):
    origin = request.headers.get("Origin", "")
    if ALLOWED_ORIGIN and origin == ALLOWED_ORIGIN:
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        resp.headers["Vary"] = "Origin"
    return resp


# ---------- contact form ----------
@app.post("/api/contact")
def contact():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form

    # hidden spam trap: real people leave it empty
    if data.get("website"):
        return jsonify(ok=True)

    if too_many(client_ip()):
        return jsonify(ok=False, error="Too many messages. Please try again later."), 429

    name = " ".join(str(data.get("name") or "").split())
    email = str(data.get("email") or "").strip()
    message = str(data.get("message") or "").strip()

    errors = {}
    if not 1 <= len(name) <= 100:
        errors["name"] = "Please enter your name."
    if len(email) > 254 or not EMAIL_RE.match(email):
        errors["email"] = "Please enter a valid email address."
    if not 5 <= len(message) <= 5000:
        errors["message"] = "Your message should be between 5 and 5000 characters."
    if errors:
        return jsonify(ok=False, errors=errors), 400

    # email a copy even if saving fails, so the message is not lost
    threading.Thread(target=send_email, args=(name, email, message), daemon=True).start()
    try:
        save_message(name, email, message)
    except Exception as exc:
        app.logger.error("Could not save message: %s", exc)
        return jsonify(ok=False, error="Your message could not be sent right now. Please try again later."), 500
    return jsonify(ok=True)


# ---------- admin inbox ----------
ADMIN_HTML = """<!doctype html>
<html lang="en"><head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Messages | Goodness Itodo</title>
<link rel="stylesheet" href="/css/style.css">
</head><body>
<main class="wrap">
  <h2 class="y" style="margin-top:36px">Messages ({{ rows|length }})</h2>
  {% for r in rows %}
  <article class="card" style="padding:18px;margin-bottom:24px">
    <h3 style="font-size:1.4rem;margin-bottom:6px">{{ r.name }}</h3>
    <p style="margin:0 0 12px"><a href="mailto:{{ r.email }}">{{ r.email }}</a> &middot; {{ r.created }} UTC</p>
    <p style="margin:0;white-space:pre-wrap;overflow-wrap:anywhere">{{ r.message }}</p>
  </article>
  {% else %}
  <p>No messages yet.</p>
  {% endfor %}
</main></body></html>"""


@app.get("/admin")
def admin():
    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        abort(404)  # admin page is off until you set a password
    auth = request.authorization
    given = (auth.password or "") if auth else ""
    if not (auth and secrets.compare_digest(given.encode(), password.encode())):
        return Response("Login required", 401,
                        {"WWW-Authenticate": 'Basic realm="Messages"'})
    try:
        rows = list_messages()
    except Exception as exc:
        app.logger.error("Could not read messages: %s", exc)
        return Response("Could not read messages from the database. Check the logs.", 500)
    resp = render_template_string(ADMIN_HTML, rows=rows)
    return Response(resp, headers={"Cache-Control": "no-store"})


# ---------- the website itself ----------
@app.get("/")
def home():
    return send_from_directory(SITE, "index.html")


@app.get("/<path:name>")
def site_files(name):
    if name in PAGES:
        return send_from_directory(SITE, name)
    first = name.split("/")[0]
    if first in FOLDERS:
        # resolve the real path and make sure it stays inside that folder
        # (blocks tricks like css/../server/app.py)
        folder = (SITE / first).resolve()
        target = (SITE / name).resolve()
        if folder in target.parents and target.is_file():
            return send_from_directory(folder, str(target.relative_to(folder)))
    abort(404)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
