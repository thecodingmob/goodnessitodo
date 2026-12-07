"""Contact form backend for Vercel.

Vercel functions have no permanent disk, so messages are not stored.
Each valid message is emailed to you instead (your inbox is the inbox).
If the email cannot be sent, the visitor sees an error and can try again.
"""
import json
import os
import re
import smtplib
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MAX_BODY = 20_000


def send_email(name, email, message):
    host = os.environ.get("SMTP_HOST")
    to = os.environ.get("NOTIFY_EMAIL")
    if not (host and to):
        raise RuntimeError("Email settings are missing")
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    port = int(os.environ.get("SMTP_PORT", "587"))

    msg = EmailMessage()
    msg["Subject"] = f"Portfolio message from {name}"
    msg["From"] = user or to
    msg["To"] = to
    msg["Reply-To"] = email
    msg.set_content(f"From: {name} <{email}>\n\n{message}")

    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=10)
    else:
        server = smtplib.SMTP(host, port, timeout=10)
        server.starttls()
    with server:
        if user and password:
            server.login(user, password)
        server.send_message(msg)


class handler(BaseHTTPRequestHandler):
    def _json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._json(405, {"ok": False, "error": "Use POST."})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > MAX_BODY:
            return self._json(413, {"ok": False, "error": "Message is too large."})

        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            data = {}
        if not isinstance(data, dict):
            data = {}

        # hidden spam trap: real people leave it empty
        if data.get("website"):
            return self._json(200, {"ok": True})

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
            return self._json(400, {"ok": False, "errors": errors})

        try:
            send_email(name, email, message)
        except Exception as exc:
            print("Email failed:", exc)  # shows in Vercel's function logs
            return self._json(502, {"ok": False,
                                    "error": "Your message could not be sent right now. Please try again later."})
        return self._json(200, {"ok": True})
