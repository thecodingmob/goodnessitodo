"""Contact form backend for Vercel.

Vercel functions have no permanent disk, so messages are not stored.
Each valid message is emailed to you instead (your inbox is the inbox).
If the email cannot be sent, the visitor sees an error and can try again.

Accepts JSON (the JavaScript form) and application/x-www-form-urlencoded
(the same form with JavaScript off). JSON requests get JSON back; plain
form posts get a small HTML page.

Spam notes: there is a honeypot field and a minimum time-to-submit check,
but no rate limiting or CAPTCHA here. Add those at the edge (for example
Vercel Firewall rate limiting or Cloudflare Turnstile) if spam becomes a
problem; in-memory counters do not work reliably in serverless functions.
"""
import html
import json
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MAX_BODY = 20_000
MIN_SUBMIT_MS = 2_000  # humans take longer than this to fill the form

PROJECT_TYPES = {
    "new-website": "New website",
    "website-redesign": "Website redesign",
    "frontend-build": "Frontend build",
    "practical-feature": "Practical feature or integration",
    "something-else": "Something else",
}
TIMELINES = {
    "as-soon-as-possible": "As soon as possible",
    "next-few-weeks": "In the next few weeks",
    "one-to-three-months": "In 1-3 months",
    "flexible": "Flexible",
}

# Browsers send an Origin header on POST. Allow the production site, this
# project's Vercel preview deployments, and local development. Extra origins
# can be added with the ALLOWED_ORIGINS env var (comma-separated).
PRODUCTION_ORIGIN = "https://goodness.cv"
PRODUCTION_ORIGINS = (
    PRODUCTION_ORIGIN,
    "https://www.goodness.cv",
    "https://goodnessitodo.vercel.app",
)


def origin_allowed(origin):
    if not origin:
        return True  # non-browser clients send no Origin; other checks still apply
    extra = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if origin in PRODUCTION_ORIGINS or origin in extra:
        return True
    parsed = urlparse(origin)
    host = parsed.hostname or ""
    if parsed.scheme in ("http", "https") and host in ("localhost", "127.0.0.1"):
        return True
    # Vercel previews for this project, e.g. goodnessitodo-git-branch-team.vercel.app
    if parsed.scheme == "https" and host.startswith("goodnessitodo-") and host.endswith(".vercel.app"):
        return True
    return False


def send_email(name, email, message, project_type="", timeline=""):
    host = os.environ.get("SMTP_HOST")
    to = os.environ.get("NOTIFY_EMAIL")
    if not (host and to):
        raise RuntimeError("Email settings are missing")
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    try:
        port = int(os.environ.get("SMTP_PORT", "587"))
    except ValueError:
        raise RuntimeError("Email settings are invalid")

    lines = [f"From: {name} <{email}>"]
    if project_type:
        lines.append(f"Project type: {PROJECT_TYPES[project_type]}")
    if timeline:
        lines.append(f"Timeline: {TIMELINES[timeline]}")
    lines += ["", message]

    msg = EmailMessage()
    msg["Subject"] = f"Portfolio message from {name}"
    msg["From"] = user or to
    msg["To"] = to
    msg["Reply-To"] = email
    msg.set_content("\n".join(lines))

    context = ssl.create_default_context()  # verified TLS, never unverified
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=10, context=context)
    else:
        server = smtplib.SMTP(host, port, timeout=10)
        server.starttls(context=context)
    with server:
        if user and password:
            server.login(user, password)
        server.send_message(msg)


class handler(BaseHTTPRequestHandler):
    # -- responses ------------------------------------------------------
    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, payload):
        self._send(status, json.dumps(payload).encode(), "application/json")

    def _html(self, status, heading, text):
        page = (
            "<!doctype html>\n"
            '<html lang="en-NG"><head><meta charset="UTF-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html.escape(heading)} | Goodness Itodo</title>"
            '<link rel="stylesheet" href="/css/style.css"></head><body>'
            '<main><section><div class="wrap">'
            f'<div class="card contact-card"><h1>{html.escape(heading)}</h1>'
            f"<p>{html.escape(text)}</p>"
            '<p><a class="btn" href="/#contact">Back to the contact form</a></p>'
            "</div></div></section></main></body></html>\n"
        )
        self._send(status, page.encode(), "text/html; charset=utf-8")

    def _wants_json(self, media_type):
        if media_type == "application/json":
            return True
        return "application/json" in (self.headers.get("Accept") or "")

    def _fail(self, status, message, wants_json, errors=None):
        if wants_json:
            payload = {"ok": False, "error": message}
            if errors:
                payload = {"ok": False, "errors": errors}
            return self._json(status, payload)
        detail = message
        if errors:
            detail = " ".join(errors.values())
        return self._html(status, "Message not sent", detail)

    def _succeed(self, wants_json):
        if wants_json:
            return self._json(200, {"ok": True})
        return self._html(200, "Thanks!",
                          "Your message has been sent. I’ll reply soon.")

    # -- requests -------------------------------------------------------
    def do_GET(self):
        self._json(405, {"ok": False, "error": "Use POST."})

    def do_POST(self):
        media_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        wants_json = self._wants_json(media_type)

        if media_type not in ("application/json", "application/x-www-form-urlencoded"):
            return self._fail(415, "Unsupported content type.", wants_json)
        if not origin_allowed(self.headers.get("Origin")):
            return self._fail(403, "This form can only be sent from the website.", wants_json)

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return self._fail(411, "Length required.", wants_json)
        if length > MAX_BODY:
            return self._fail(413, "Message is too large.", wants_json)

        raw = self.rfile.read(length)
        if len(raw) < length:
            return self._fail(400, "The message was incomplete. Please try again.", wants_json)

        if media_type == "application/json":
            try:
                data = json.loads(raw)
            except ValueError:
                return self._fail(400, "The message could not be read. Please try again.", wants_json)
            if not isinstance(data, dict):
                return self._fail(400, "The message could not be read. Please try again.", wants_json)
        else:
            parsed = parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True)
            data = {key: values[0] if values else "" for key, values in parsed.items()}

        # Hidden spam trap: real people leave it empty. The field name is
        # meaningless on purpose, so browsers do not autofill it.
        if data.get("hp_check_7f3"):
            return self._succeed(wants_json)  # fake success, send nothing

        # Submitted implausibly fast: almost certainly a bot. Only checked
        # when the JavaScript form sent a timing value, so no-JS visitors
        # are never penalised for a missing one.
        elapsed = data.get("form_elapsed_ms")
        try:
            if elapsed is not None and int(elapsed) < MIN_SUBMIT_MS:
                return self._succeed(wants_json)
        except (TypeError, ValueError):
            pass

        name = " ".join(str(data.get("name") or "").split())
        email = str(data.get("email") or "").strip()
        message = str(data.get("message") or "").strip()
        project_type = str(data.get("project_type") or "").strip()
        timeline = str(data.get("timeline") or "").strip()

        errors = {}
        if not 1 <= len(name) <= 100:
            errors["name"] = "Please enter your name."
        if len(email) > 254 or not EMAIL_RE.match(email):
            errors["email"] = "Please enter a valid email address."
        if not 5 <= len(message) <= 5000:
            errors["message"] = "Your message should be between 5 and 5000 characters."
        if project_type and project_type not in PROJECT_TYPES:
            errors["project_type"] = "Please choose a project type from the list."
        if timeline and timeline not in TIMELINES:
            errors["timeline"] = "Please choose a timeline from the list."
        if errors:
            return self._fail(400, "Please check the form and try again.", wants_json, errors)

        try:
            send_email(name, email, message, project_type, timeline)
        except Exception as exc:
            print("Email failed:", exc)  # shows in Vercel's function logs
            return self._fail(502, "Your message could not be sent right now. "
                                   "Please try again later.", wants_json)
        return self._succeed(wants_json)
