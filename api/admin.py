"""Password-protected admin backend for adding projects and blog posts.

Security model
--------------
- The password, session-signing secret and GitHub token live only in Vercel
  environment variables. Nothing secret is in this file or sent to the browser.
- Login compares the password in constant time and sets an HttpOnly, Secure,
  SameSite=Strict cookie containing an HMAC-signed, expiring session.
- Every request must be same-origin JSON with a custom header; changes also
  need the per-session CSRF token returned at login (kept in page memory only).
- Publishing commits to GitHub from the server with a fine-grained token that
  should be restricted to this one repository with Contents read/write only.
  Vercel then redeploys from that commit, exactly like a normal push.
- If any required environment variable is missing, the admin fails closed.

Required environment variables: ADMIN_PASSWORD, ADMIN_SESSION_SECRET,
GITHUB_TOKEN. Optional: GITHUB_OWNER, GITHUB_REPO, GITHUB_BRANCH,
ALLOWED_ORIGINS.
"""
import base64
import datetime
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler

BASE_URL = "https://goodness.cv"
PRODUCTION_ORIGIN = BASE_URL
PRODUCTION_ORIGINS = (
    BASE_URL,
    "https://www.goodness.cv",
    "https://goodnessitodo.vercel.app",
)
SESSION_COOKIE = "portfolio_admin"
SESSION_SECONDS = 12 * 60 * 60
MAX_IMAGE_BYTES = 1_500_000
BODY_LIMITS = {
    "status": 4_000,
    "login": 4_000,
    "logout": 4_000,
    "list": 4_000,
    "add_project": 2_400_000,  # a 1.5 MB image is about 2 MB in base64
    "add_post": 160_000,
}
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
MONTHS_SHORT = [m[:3] for m in MONTHS]

# Best-effort login throttling. Serverless instances do not share memory, so
# this slows casual guessing on one instance only; the real protection is a
# long, unique ADMIN_PASSWORD. See DEPLOY-VERCEL.md.
_login_attempts = {}


class AdminError(Exception):
    def __init__(self, status, message, errors=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.errors = errors


class GitHubError(AdminError):
    def __init__(self, status, message):
        super().__init__(502, message)
        self.github_status = status


# --------------------------------------------------------------------------
# Configuration and sessions
# --------------------------------------------------------------------------

def env_config(env=None):
    env = os.environ if env is None else env
    config = {
        "password": env.get("ADMIN_PASSWORD", ""),
        "secret": env.get("ADMIN_SESSION_SECRET", ""),
        "token": env.get("GITHUB_TOKEN", ""),
        "owner": env.get("GITHUB_OWNER", "thecodingmob").strip(),
        "repo": env.get("GITHUB_REPO", "goodnessitodo").strip(),
        "branch": env.get("GITHUB_BRANCH", "main").strip(),
    }
    missing = []
    if len(config["password"]) < 12:
        missing.append("ADMIN_PASSWORD (at least 12 characters)")
    if len(config["secret"]) < 32:
        missing.append("ADMIN_SESSION_SECRET (at least 32 characters)")
    if not config["token"]:
        missing.append("GITHUB_TOKEN")
    if not config["owner"] or not config["repo"] or not BRANCH_RE.match(config["branch"]):
        missing.append("GITHUB_OWNER / GITHUB_REPO / GITHUB_BRANCH")
    config["missing"] = missing
    config["configured"] = not missing
    return config


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64url(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_session(secret, now=None):
    now = int(time.time()) if now is None else int(now)
    payload = {"exp": now + SESSION_SECONDS, "csrf": secrets.token_urlsafe(32)}
    body = _b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64url(sig)}", payload["csrf"]


def verify_session(token, secret, now=None):
    if not token or not secret or "." not in token:
        return None
    body, _, sig = token.partition(".")
    expected = hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    try:
        given = _unb64url(sig)
        payload = json.loads(_unb64url(body))
    except Exception:
        return None
    if not hmac.compare_digest(expected, given):
        return None
    now = int(time.time()) if now is None else int(now)
    if not isinstance(payload, dict) or int(payload.get("exp", 0)) <= now:
        return None
    if not payload.get("csrf"):
        return None
    return payload


def origin_allowed(origin, env=None):
    """Same allowlist idea as api/contact.py, but stricter: the admin is a
    browser-only tool, so a missing Origin is rejected by the caller."""
    if not origin:
        return False
    env = os.environ if env is None else env
    extra = [o.strip() for o in env.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if origin in PRODUCTION_ORIGINS or origin in extra:
        return True
    parsed = urllib.parse.urlparse(origin)
    host = parsed.hostname or ""
    if parsed.scheme in ("http", "https") and host in ("localhost", "127.0.0.1"):
        return True
    return (parsed.scheme == "https" and host.startswith("goodnessitodo-")
            and host.endswith(".vercel.app"))


def lagos_today(now=None):
    """Africa/Lagos is UTC+1 all year (no daylight saving)."""
    now = datetime.datetime.now(datetime.timezone.utc) if now is None else now
    return (now + datetime.timedelta(hours=1)).date()


# --------------------------------------------------------------------------
# Validation helpers
# --------------------------------------------------------------------------

def slugify(text, max_length=70):
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = text.encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:max_length].strip("-")


def _text(data, field, label, errors, required=True, max_length=200, min_length=0):
    value = " ".join(str(data.get(field) or "").split())
    if required and len(value) < max(1, min_length):
        errors[field] = f"Please enter {label}."
    elif len(value) > max_length:
        errors[field] = f"{label.capitalize()} must be {max_length} characters or fewer."
    return value


def _https_url(value, field, errors, required=False):
    value = str(value or "").strip()
    if not value:
        if required:
            errors[field] = "Please enter a live site URL starting with https://."
        return ""
    parsed = urllib.parse.urlparse(value)
    if (parsed.scheme != "https" or not parsed.hostname
            or parsed.username or parsed.password or len(value) > 500
            or any(c in value for c in ' \t\r\n"<>')):
        errors[field] = "Use a full https:// URL with no spaces."
        return ""
    return value


def _lines(value, max_items, max_length):
    if isinstance(value, list):
        raw = value
    else:
        raw = str(value or "").splitlines()
    lines = [" ".join(str(item).split()) for item in raw]
    return [line[:max_length] for line in lines if line][:max_items]


def sniff_image(raw):
    """Return (extension, mime) from the file bytes, never the filename."""
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


def validate_project(data):
    errors = {}
    title = _text(data, "title", "a project title", errors, max_length=100)
    category = _text(data, "category", "a category", errors, max_length=40)
    description = _text(data, "description", "a short description", errors,
                        max_length=240, min_length=10)
    url = _https_url(data.get("url"), "url", errors)
    image_url = _https_url(data.get("imageUrl"), "imageUrl", errors)

    details = str(data.get("details") or "").strip()
    if len(details) > 3000:
        errors["details"] = "The longer description must be 3000 characters or fewer."
    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n", details) if p.strip()]

    tools = []
    for tag in str(data.get("tools") or "").split(","):
        tag = " ".join(tag.split())[:30]
        if tag and tag not in tools:
            tools.append(tag)
    tools = tools[:10]
    highlights = _lines(data.get("highlights"), 8, 160)

    accent = str(data.get("accent") or "pink").strip().lower()
    if accent not in ("pink", "yellow"):
        errors["accent"] = "Choose pink or yellow."
        accent = "pink"

    order = data.get("order")
    if order in ("", None):
        order = None
    else:
        try:
            order = int(order)
            if not 1 <= order <= 999:
                raise ValueError
        except (TypeError, ValueError):
            errors["order"] = "Order must be a whole number from 1 to 999."
            order = None

    image_bytes = None
    image_ext = None
    encoded = str(data.get("imageData") or "")
    if encoded:
        if "," in encoded and encoded.startswith("data:"):
            encoded = encoded.split(",", 1)[1]
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except Exception:
            errors["image"] = "That image could not be read. Try a JPG, PNG or WebP file."
            image_bytes = None
        if image_bytes is not None:
            if len(image_bytes) > MAX_IMAGE_BYTES:
                errors["image"] = "That image is over 1.5 MB. Please use a smaller one."
            sniffed = sniff_image(image_bytes)
            if not sniffed:
                errors["image"] = "That file is not a JPG, PNG or WebP image."
            else:
                image_ext = sniffed[0]
    if image_bytes and image_url:
        errors["image"] = "Choose either an image upload or an image URL, not both."
    if not image_bytes and not image_url and "image" not in errors:
        errors["image"] = "Add a project image (upload or https URL)."

    project_id = slugify(title)
    if title and not project_id:
        errors["title"] = "That title needs at least one letter or number."

    if errors:
        raise AdminError(400, "Please check the project form and try again.", errors)
    project = {
        "id": project_id,
        "title": title,
        "category": category,
        "description": description,
        "text": paragraphs or [description],
        "image": image_url,  # replaced with the committed path on upload
        "imageAlt": f"Screenshot of the {title} website",
        "tools": tools,
        "highlights": highlights,
        "url": url,
        "accent": accent,
        "order": order,
        "featured": bool(data.get("featured")),
    }
    return project, image_bytes, image_ext


def validate_post(data, today=None):
    errors = {}
    today = today or lagos_today()
    title = _text(data, "title", "a post title", errors, max_length=140, min_length=5)
    topic = _text(data, "topic", "a topic", errors, max_length=40)
    excerpt = _text(data, "excerpt", "a short excerpt", errors,
                    max_length=300, min_length=20)
    body = str(data.get("body") or "").strip()
    if len(body) < 100:
        errors["body"] = "Write a little more — at least 100 characters."
    if len(body) > 60000:
        errors["body"] = "That post is too long for this form (60,000 characters max)."

    slug = slugify(data.get("slug") or title)
    if not slug or not SLUG_RE.match(slug):
        errors["slug"] = "The slug needs lowercase letters, numbers and hyphens only."

    date_text = str(data.get("date") or today.isoformat()).strip()
    try:
        date = datetime.date.fromisoformat(date_text)
        if date > today:
            errors["date"] = "That date is in the future. The post would publish now, so use today or earlier."
    except ValueError:
        errors["date"] = "Use a date like 2026-12-12."
        date = today

    if errors:
        raise AdminError(400, "Please check the blog form and try again.", errors)
    words = len(re.findall(r"\S+", re.sub(r"[#>*`\-]", " ", body)))
    post = {
        "slug": slug,
        "title": title,
        "date": date.isoformat(),
        "modified": today.isoformat(),
        "topic": topic,
        "excerpt": excerpt,
        "readingMinutes": max(1, round(words / 200)),
        "url": f"blog/{slug}.html",
    }
    return post, body


# --------------------------------------------------------------------------
# Safe rendering (everything user-supplied is escaped first)
# --------------------------------------------------------------------------

def _inline(text):
    """Bold and https links only, applied after escaping, so raw HTML in a
    post can never become markup on the site."""
    out = html.escape(text)
    out = re.sub(r"\[([^\]]{1,120})\]\((https://[^\s)]+)\)",
                 r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', out)
    out = re.sub(r"\*\*([^*]{1,300})\*\*", r"<strong>\1</strong>", out)
    return out


def render_markdown(body):
    """Small, safe subset: paragraphs, ## / ### headings, - lists, **bold**,
    [text](https://…) links. Anything else is shown as plain text."""
    blocks = re.split(r"\n\s*\n", str(body or "").strip())
    rendered = []
    for block in blocks:
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        if len(lines) == 1 and lines[0].startswith("### "):
            rendered.append(f"<h3>{_inline(lines[0][4:].strip())}</h3>")
        elif len(lines) == 1 and lines[0].startswith("## "):
            rendered.append(f"<h2>{_inline(lines[0][3:].strip())}</h2>")
        elif all(line.startswith("- ") for line in lines):
            items = "".join(f"<li>{_inline(line[2:].strip())}</li>" for line in lines)
            rendered.append(f"<ul>{items}</ul>")
        else:
            rendered.append(f"<p>{_inline(' '.join(line.strip() for line in lines))}</p>")
    return "\n        ".join(rendered)


def esc(value):
    return html.escape(str(value or ""), quote=True)


def format_date(iso, long=False):
    date = datetime.date.fromisoformat(iso)
    month = MONTHS[date.month - 1] if long else MONTHS_SHORT[date.month - 1]
    return f"{date.day} {month} {date.year}"


def sorted_projects(projects):
    return sorted(projects,
                  key=lambda p: (not p.get("featured"), p.get("order") or 999,
                                 str(p.get("title", "")).lower()))


def sorted_posts(posts):
    return sorted(posts, key=lambda p: (p.get("date", ""), p.get("title", "")),
                  reverse=True)


def project_cards_html(projects):
    cards = []
    for p in sorted_projects(projects):
        accent = p.get("accent") if p.get("accent") in ("pink", "yellow") else "pink"
        image = esc(p.get("image", ""))
        live = ""
        if p.get("url"):
            live = (f'<a class="btn alt" href="{esc(p["url"])}" target="_blank" '
                    f'rel="noopener noreferrer">Visit live site</a>')
        cards.append(
            '        <article class="card proj">\n'
            f'          <div class="top shot shot-{accent}"><img src="{image}" '
            f'alt="{esc(p.get("imageAlt", ""))}" width="720" height="450" loading="lazy">'
            f'<span>{esc(p.get("category", ""))}</span></div>\n'
            f'          <div class="body"><h3>{esc(p.get("title", ""))}</h3>'
            f'<p>{esc(p.get("description", ""))}</p></div>\n'
            f'          <div class="foot"><button type="button" class="btn" '
            f'data-project="{esc(p.get("id", ""))}">View project</button>{live}</div>\n'
            '        </article>')
    return "\n".join(cards)


def post_cards_html(posts):
    cards = []
    for index, p in enumerate(sorted_posts(posts)):
        featured = " featured" if index == 0 else ""
        cards.append(
            f'        <article class="card post{featured}">\n'
            f'          <div class="top bg-yellow"><span>{esc(p.get("topic", ""))}</span>'
            f'<span><time datetime="{esc(p.get("date", ""))}">'
            f'{esc(format_date(p["date"]))}</time> &middot; '
            f'{int(p.get("readingMinutes") or 1)} min read</span></div>\n'
            f'          <div class="body">\n'
            f'            <h2>{esc(p.get("title", ""))}</h2>\n'
            f'            <p>{esc(p.get("excerpt", ""))}</p>\n'
            '          </div>\n'
            f'          <div class="foot"><a class="btn" href="{esc(p.get("url", ""))}">'
            'Read post</a></div>\n'
            '        </article>')
    return "\n".join(cards)


def _replace_between(text, start, end, replacement, label):
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pattern.search(text):
        raise AdminError(502, f"The site template is missing its {label} markers. "
                              "Nothing was published.")
    return pattern.sub(start + "\n" + replacement + "\n        " + end, text, count=1)


def _jsonld_blocks(text):
    return re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)


def _csp_hash(block):
    return base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()


def _rewrite_jsonld(text, mutate):
    match = re.search(r'(<script type="application/ld\+json">)(.*?)(\s*</script>)',
                      text, re.S)
    if not match:
        return text
    try:
        data = json.loads(match.group(2))
    except ValueError:
        return text
    mutate(data)
    dumped = json.dumps(data, indent=2, ensure_ascii=False).replace("</", "<\\/")
    return text[:match.start(2)] + "\n" + dumped + text[match.end(2):]


def update_index_html(text, projects):
    text = _replace_between(text, "<!-- projects:start -->", "<!-- projects:end -->",
                            project_cards_html(projects), "projects")

    def mutate(data):
        for node in data.get("@graph", []):
            if node.get("@type") == "ItemList":
                node["itemListElement"] = [
                    {"@type": "ListItem", "position": i + 1,
                     "item": {"@type": "CreativeWork", "name": p.get("title", ""),
                              "url": p.get("url") or BASE_URL + "/#projects",
                              "description": p.get("description", ""),
                              "creator": {"@id": BASE_URL + "/#person"}}}
                    for i, p in enumerate(sorted_projects(projects))]
    return _rewrite_jsonld(text, mutate)


def update_blog_html(text, posts):
    text = _replace_between(text, "<!-- posts:start -->", "<!-- posts:end -->",
                            post_cards_html(posts), "posts")

    def mutate(data):
        data["blogPost"] = [
            {"@type": "BlogPosting", "headline": p.get("title", ""),
             "url": f"{BASE_URL}/{p.get('url', '')}",
             "datePublished": p.get("date", "")}
            for p in sorted_posts(posts)]
    return _rewrite_jsonld(text, mutate)


def update_vercel_csp(vercel_text, old_texts, new_texts):
    """Keep the strict CSP hashes in step with changed JSON-LD blocks."""
    try:
        vercel = json.loads(vercel_text)
    except ValueError:
        raise AdminError(502, "vercel.json could not be read. Nothing was published.")
    old_hashes = {_csp_hash(b) for t in old_texts for b in _jsonld_blocks(t)}
    new_hashes = [_csp_hash(b) for t in new_texts for b in _jsonld_blocks(t)]
    for rule in vercel.get("headers", []):
        for header in rule.get("headers", []):
            if header.get("key") != "Content-Security-Policy":
                continue
            parts = []
            for part in header.get("value", "").split(";"):
                part = part.strip()
                if not part:
                    continue
                if part.startswith("script-src"):
                    tokens = [t for t in part.split()
                              if not (t.startswith("'sha256-")
                                      and t.strip("'").removeprefix("sha256-") in old_hashes)]
                    for digest in new_hashes:
                        token = f"'sha256-{digest}'"
                        if token not in tokens:
                            tokens.append(token)
                    part = " ".join(tokens)
                parts.append(part)
            header["value"] = "; ".join(parts)
    return json.dumps(vercel, indent=2, ensure_ascii=False) + "\n"


def sitemap_xml(existing_text, posts, today):
    dates = {}
    for loc, lastmod in re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>",
                                   existing_text or ""):
        dates[loc] = lastmod
    blog_date = max([today.isoformat()] + [p.get("modified", "") for p in posts])
    urls = [(BASE_URL + "/", dates.get(BASE_URL + "/", today.isoformat())),
            (BASE_URL + "/blog.html", blog_date)]
    urls += [(f"{BASE_URL}/{p['url']}", p.get("modified") or p["date"])
             for p in sorted_posts(posts)]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    lines += [f"  <url><loc>{esc(u)}</loc><lastmod>{esc(d)}</lastmod></url>"
              for u, d in urls]
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def feed_xml(posts, today):
    ordered = sorted_posts(posts)
    updated = max([today.isoformat()] + [p.get("modified", "") for p in ordered])
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<feed xmlns="http://www.w3.org/2005/Atom">',
             "  <title>Goodness Itodo’s blog</title>",
             "  <subtitle>Notes on building websites, learning on a mobile-first "
             "setup, and growing BrandME.</subtitle>",
             f'  <link href="{BASE_URL}/blog.html"/>',
             f'  <link rel="self" href="{BASE_URL}/feed.xml"/>',
             f"  <id>{BASE_URL}/blog.html</id>",
             f"  <updated>{esc(updated)}T00:00:00Z</updated>",
             "  <author><name>Goodness Itodo</name></author>"]
    for p in ordered:
        url = f"{BASE_URL}/{p['url']}"
        lines += ["  <entry>",
                  f"    <title>{esc(p['title'])}</title>",
                  f'    <link href="{esc(url)}"/>',
                  f"    <id>{esc(url)}</id>",
                  f"    <published>{esc(p['date'])}T00:00:00Z</published>",
                  f"    <updated>{esc(p.get('modified') or p['date'])}T00:00:00Z</updated>",
                  f"    <summary>{esc(p['excerpt'])}</summary>",
                  "  </entry>"]
    lines.append("</feed>")
    return "\n".join(lines) + "\n"


def article_html(post, body):
    title = esc(post["title"])
    excerpt = esc(post["excerpt"])
    url = f"{BASE_URL}/{post['url']}"
    jsonld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post["title"],
        "description": post["excerpt"],
        "datePublished": post["date"],
        "dateModified": post["modified"],
        "inLanguage": "en-NG",
        "image": BASE_URL + "/img/og-image.png",
        "mainEntityOfPage": url,
        "author": {"@type": "Person", "name": "Goodness Itodo", "url": BASE_URL + "/"},
        "publisher": {"@type": "Person", "name": "Goodness Itodo", "url": BASE_URL + "/"},
    }
    dumped = json.dumps(jsonld, indent=2, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="en-NG">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title} | Goodness Itodo</title>
<meta name="description" content="{excerpt}">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#FFD23F">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#16112B">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:locale" content="en_NG">
<meta property="og:site_name" content="Goodness Itodo">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{excerpt}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE_URL}/img/og-image.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Goodness Itodo, web developer. Websites in 7 days or less.">
<meta property="article:published_time" content="{post['date']}">
<meta property="article:author" content="{BASE_URL}/">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{excerpt}">
<meta name="twitter:image" content="{BASE_URL}/img/og-image.png">
<meta name="twitter:image:alt" content="Goodness Itodo, web developer. Websites in 7 days or less.">
<meta name="twitter:creator" content="@thecodingmob">
<link rel="alternate" type="application/atom+xml" title="Goodness Itodo’s blog" href="../feed.xml">
<link rel="preload" href="../css/Mograph.ttf" as="font" type="font/ttf" crossorigin>
<link rel="preload" href="../css/artifictrial-black.otf" as="font" type="font/otf" crossorigin>
<link rel="icon" href="../img/favicon.ico" sizes="48x48">
<link rel="icon" type="image/png" sizes="32x32" href="../img/favicon-32.png">
<link rel="apple-touch-icon" href="../img/apple-touch-icon.png">
<link rel="stylesheet" href="../css/style.css">
<script type="application/ld+json">
{dumped}
</script>
</head>
<body>
<header>
  <div class="wrap">
    <a class="logo" href="../index.html" aria-label="Goodness Itodo, home">GI</a>
    <nav aria-label="Main">
      <ul>
        <li><a href="../index.html#about">About</a></li>
        <li><a href="../index.html#projects">Work</a></li>
        <li><a href="../blog.html" aria-current="page">Blog</a></li>
        <li><a href="../index.html#contact">Contact</a></li>
      </ul>
    </nav>
  </div>
</header>

<main>
  <section class="article-head">
    <div class="wrap">
      <p class="crumb"><a href="../blog.html">&larr; All posts</a></p>
      <h1>{title}</h1>
      <p class="meta">By <a href="../index.html">Goodness Itodo</a> &middot; <time datetime="{post['date']}">{format_date(post['date'], long=True)}</time> &middot; {post['readingMinutes']} min read</p>
    </div>
  </section>

  <section class="article-body">
    <div class="wrap">
      <article class="card prose">
        {render_markdown(body)}

        <p>If you need a fast, mobile-friendly website for your business, take a look at <a href="https://brandme.com.ng" target="_blank" rel="noopener noreferrer">BrandME</a>, or <a href="../index.html#contact">send me a message</a>.</p>
      </article>
    </div>
  </section>
</main>

<footer>
  <div class="wrap">
    <ul>
      <li><a class="chip" href="../index.html">Home</a></li>
      <li><a class="chip" href="../blog.html">Blog</a></li>
      <li><a class="chip" href="mailto:itodogoodness01@gmail.com">Email</a></li>
      <li><a class="chip" href="https://www.linkedin.com/in/goodness-itodo-968410326" target="_blank" rel="noopener noreferrer">LinkedIn</a></li>
      <li><a class="chip" href="https://goodnessitodo.substack.com" target="_blank" rel="noopener noreferrer">Substack</a></li>
      <li><a class="chip" href="https://www.tiktok.com/@codewithgoody" target="_blank" rel="noopener noreferrer">TikTok</a></li>
      <li><a class="chip" href="https://github.com/thecodingmob" target="_blank" rel="noopener noreferrer">GitHub</a></li>
      <li><a class="chip" href="https://x.com/thecodingmob" target="_blank" rel="noopener noreferrer">X</a></li>
    </ul>
    <small>&copy; 2026 Goodness Itodo. All rights reserved.</small>
  </div>
</footer>
</body>
</html>
"""


# --------------------------------------------------------------------------
# GitHub publishing (server-side token only)
# --------------------------------------------------------------------------

class GitHubClient:
    def __init__(self, config, opener=None):
        self.owner = config["owner"]
        self.repo = config["repo"]
        self.branch = config["branch"]
        self.token = config["token"]
        self.opener = opener or urllib.request.urlopen

    def request(self, method, path, payload=None):
        url = "https://api.github.com" + path
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "goodnessitodo-admin",
            "Content-Type": "application/json",
        })
        try:
            with self.opener(req, timeout=20) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = str(json.loads(exc.read()).get("message", ""))[:200]
            except Exception:
                pass
            raise GitHubError(exc.code,
                              f"GitHub rejected the publish step ({exc.code}). {detail}".strip())
        except Exception:
            raise GitHubError(0, "GitHub could not be reached. Nothing was published.")

    def _repo_path(self, suffix):
        owner = urllib.parse.quote(self.owner, safe="")
        repo = urllib.parse.quote(self.repo, safe="")
        return f"/repos/{owner}/{repo}{suffix}"

    def head_sha(self):
        branch = urllib.parse.quote(self.branch, safe="")
        data = self.request("GET", self._repo_path(f"/git/ref/heads/{branch}"))
        return data["object"]["sha"]

    def tree_sha(self, commit_sha):
        data = self.request("GET", self._repo_path(f"/git/commits/{commit_sha}"))
        return data["tree"]["sha"]

    def get_file_text(self, path, ref):
        quoted = urllib.parse.quote(path, safe="/")
        try:
            data = self.request(
                "GET", self._repo_path(f"/contents/{quoted}?ref={urllib.parse.quote(ref)}"))
        except GitHubError as exc:
            if exc.github_status == 404:
                return None
            raise
        if data.get("encoding") != "base64" or "content" not in data:
            raise GitHubError(502, f"{path} could not be read from GitHub.")
        return base64.b64decode(data["content"]).decode("utf-8")

    def create_blob(self, content):
        if isinstance(content, bytes):
            payload = {"content": base64.b64encode(content).decode(),
                       "encoding": "base64"}
        else:
            payload = {"content": content, "encoding": "utf-8"}
        return self.request("POST", self._repo_path("/git/blobs"), payload)["sha"]

    def publish(self, files, message, head_sha):
        """One atomic commit containing every changed file."""
        tree = [{"path": path, "mode": "100644", "type": "blob",
                 "sha": self.create_blob(content)}
                for path, content in files.items()]
        new_tree = self.request("POST", self._repo_path("/git/trees"), {
            "base_tree": self.tree_sha(head_sha), "tree": tree})["sha"]
        commit = self.request("POST", self._repo_path("/git/commits"), {
            "message": message, "tree": new_tree, "parents": [head_sha]})
        branch = urllib.parse.quote(self.branch, safe="")
        self.request("PATCH", self._repo_path(f"/git/refs/heads/{branch}"), {
            "sha": commit["sha"], "force": False})
        return {"sha": commit["sha"],
                "url": f"https://github.com/{self.owner}/{self.repo}/commit/{commit['sha']}"}


def publish_with_retry(client, mutator):
    """mutator(client, head_sha) -> (files, message, result).

    If the branch moved under us, re-read everything and rebuild the change
    once, rather than overwriting someone else's commit.
    """
    for attempt in range(2):
        head = client.head_sha()
        files, message, result = mutator(client, head)
        try:
            commit = client.publish(files, message, head)
        except GitHubError as exc:
            if exc.github_status in (409, 422) and attempt == 0:
                continue
            if exc.github_status in (409, 422):
                raise AdminError(409, "The site changed while publishing. "
                                      "Please try again — nothing was overwritten.")
            raise
        result.update(commit)
        return result
    raise AdminError(409, "The site changed while publishing. Please try again.")


def _read_json(client, head, path, key):
    text = client.get_file_text(path, head)
    if text is None:
        raise AdminError(502, f"{path} is missing on GitHub. Nothing was published.")
    try:
        data = json.loads(text)
        items = data[key]
        if not isinstance(items, list):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise AdminError(502, f"{path} could not be read. Nothing was published.")
    return items


def _read_required(client, head, path):
    text = client.get_file_text(path, head)
    if text is None:
        raise AdminError(502, f"{path} is missing on GitHub. Nothing was published.")
    return text


def _dump(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def add_project(client, project, image_bytes, image_ext):
    def mutator(client, head):
        projects = _read_json(client, head, "data/projects.json", "projects")
        if any(p.get("id") == project["id"] for p in projects):
            raise AdminError(400, "Please check the project form and try again.",
                             {"title": "A project with a very similar title already exists."})
        new = dict(project)
        files = {}
        if image_bytes:
            image_path = f"img/projects/{new['id']}.{image_ext}"
            if client.get_file_text(image_path, head) is not None:
                raise AdminError(400, "Please check the project form and try again.",
                                 {"image": "An image with that name already exists."})
            new["image"] = image_path
            files[image_path] = image_bytes
        if new.get("order") is None:
            new["order"] = max([p.get("order") or 0 for p in projects], default=0) + 1
        projects.append(new)
        old_index = _read_required(client, head, "index.html")
        old_vercel = _read_required(client, head, "vercel.json")
        new_index = update_index_html(old_index, projects)
        files["data/projects.json"] = _dump({"projects": projects})
        files["index.html"] = new_index
        files["vercel.json"] = update_vercel_csp(old_vercel, [old_index], [new_index])
        return files, f"Add project: {new['title']}", {"project": new}
    return publish_with_retry(client, mutator)


def add_post(client, post, body, today=None):
    today = today or lagos_today()

    def mutator(client, head):
        posts = _read_json(client, head, "data/posts.json", "posts")
        if any(p.get("slug") == post["slug"] for p in posts):
            raise AdminError(400, "Please check the blog form and try again.",
                             {"slug": "A post with that slug already exists."})
        article_path = post["url"]
        if client.get_file_text(article_path, head) is not None:
            raise AdminError(400, "Please check the blog form and try again.",
                             {"slug": "A post file with that slug already exists."})
        posts.append(post)
        old_blog = _read_required(client, head, "blog.html")
        old_sitemap = _read_required(client, head, "sitemap.xml")
        old_vercel = _read_required(client, head, "vercel.json")
        new_blog = update_blog_html(old_blog, posts)
        article = article_html(post, body)
        files = {
            "data/posts.json": _dump({"posts": posts}),
            article_path: article,
            "blog.html": new_blog,
            "sitemap.xml": sitemap_xml(old_sitemap, posts, today),
            "feed.xml": feed_xml(posts, today),
            "vercel.json": update_vercel_csp(old_vercel, [old_blog],
                                             [new_blog, article]),
        }
        return files, f"Add blog post: {post['title']}", {"post": post}
    return publish_with_retry(client, mutator)


def list_content(client):
    head = client.head_sha()
    projects = _read_json(client, head, "data/projects.json", "projects")
    posts = _read_json(client, head, "data/posts.json", "posts")
    return {
        "projects": [{"id": p.get("id"), "title": p.get("title"),
                      "category": p.get("category"), "url": p.get("url")}
                     for p in sorted_projects(projects)],
        "posts": [{"slug": p.get("slug"), "title": p.get("title"),
                   "date": p.get("date"), "topic": p.get("topic"),
                   "url": p.get("url")} for p in sorted_posts(posts)],
    }


# --------------------------------------------------------------------------
# HTTP handler
# --------------------------------------------------------------------------

def login_throttled(key, now=None):
    now = time.time() if now is None else now
    attempts = [t for t in _login_attempts.get(key, []) if now - t < 900]
    _login_attempts[key] = attempts
    return len(attempts) >= 8


def record_login_failure(key, now=None):
    now = time.time() if now is None else now
    _login_attempts.setdefault(key, []).append(now)


class handler(BaseHTTPRequestHandler):
    def _send(self, status, payload, cookie=None):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def _fail(self, error):
        payload = {"ok": False, "error": error.message}
        if error.errors:
            payload["errors"] = error.errors
        self._send(error.status, payload)

    def _session(self, config):
        cookie = self.headers.get("Cookie") or ""
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == SESSION_COOKIE:
                return verify_session(value, config["secret"])
        return None

    def _require_auth(self, config, csrf=False):
        session = self._session(config)
        if not session:
            raise AdminError(401, "Please log in again.")
        if csrf and not hmac.compare_digest(
                str(self.headers.get("X-CSRF-Token") or ""), session["csrf"]):
            raise AdminError(403, "That request could not be verified. Refresh and try again.")
        return session

    def do_GET(self):
        self._send(405, {"ok": False, "error": "Use POST."})

    def do_POST(self):
        try:
            self._post()
        except AdminError as error:
            self._fail(error)
        except Exception as exc:  # never leak internals to the browser
            print("Admin failed:", type(exc).__name__, exc)
            self._fail(AdminError(500, "Something went wrong. Nothing was published."))

    def _post(self):
        config = env_config()
        media_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if media_type != "application/json":
            raise AdminError(415, "Unsupported content type.")
        if self.headers.get("X-Admin-Request") != "1":
            raise AdminError(403, "That request could not be verified.")
        if not origin_allowed(self.headers.get("Origin")):
            raise AdminError(403, "The admin can only be used from the website.")

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            raise AdminError(411, "Length required.")
        if length > max(BODY_LIMITS.values()):
            raise AdminError(413, "That submission is too large.")
        raw = self.rfile.read(length)
        if len(raw) < length:
            raise AdminError(400, "The submission was incomplete. Please try again.")
        try:
            data = json.loads(raw)
        except ValueError:
            raise AdminError(400, "The submission could not be read.")
        if not isinstance(data, dict):
            raise AdminError(400, "The submission could not be read.")

        action = str(data.get("action") or "")
        if action not in BODY_LIMITS:
            raise AdminError(400, "Unknown admin action.")
        if length > BODY_LIMITS[action]:
            raise AdminError(413, "That submission is too large.")

        if action == "status":
            session = self._session(config) if config["configured"] else None
            return self._send(200, {
                "ok": True,
                "configured": config["configured"],
                "missing": config["missing"],
                "authenticated": bool(session),
                "csrf": session["csrf"] if session else None,
                "today": lagos_today().isoformat(),
            })

        if not config["configured"]:
            raise AdminError(
                503, "The admin is not set up yet. Add the missing environment "
                     "variables on Vercel, then redeploy: "
                     + ", ".join(config["missing"]) + ".")

        if action == "login":
            forwarded = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            key = forwarded or (self.client_address[0] if self.client_address else "unknown")
            if login_throttled(key):
                raise AdminError(429, "Too many login attempts. Wait a few minutes and try again.")
            password = str(data.get("password") or "")
            if not hmac.compare_digest(password.encode(), config["password"].encode()):
                record_login_failure(key)
                time.sleep(0.6)  # slow guessing down a little
                raise AdminError(401, "That password is not correct.")
            _login_attempts.pop(key, None)
            token, csrf = make_session(config["secret"])
            cookie = (f"{SESSION_COOKIE}={token}; Path=/api/admin; Max-Age={SESSION_SECONDS}; "
                      "HttpOnly; Secure; SameSite=Strict")
            return self._send(200, {"ok": True, "csrf": csrf,
                                    "today": lagos_today().isoformat()}, cookie=cookie)

        if action == "logout":
            self._require_auth(config, csrf=True)
            cookie = (f"{SESSION_COOKIE}=; Path=/api/admin; Max-Age=0; "
                      "HttpOnly; Secure; SameSite=Strict")
            return self._send(200, {"ok": True}, cookie=cookie)

        client = GitHubClient(config)
        if action == "list":
            self._require_auth(config)
            return self._send(200, {"ok": True, **list_content(client)})

        self._require_auth(config, csrf=True)
        if action == "add_project":
            project, image_bytes, image_ext = validate_project(data)
            result = add_project(client, project, image_bytes, image_ext)
            return self._send(200, {
                "ok": True,
                "message": "Project published to GitHub. Vercel will redeploy "
                           "the site shortly — give it about a minute, then refresh.",
                "commitUrl": result["url"],
                "project": result["project"],
            })
        if action == "add_post":
            post, body = validate_post(data)
            result = add_post(client, post, body)
            return self._send(200, {
                "ok": True,
                "message": "Blog post published to GitHub. Vercel will redeploy "
                           "the site shortly — give it about a minute, then refresh.",
                "commitUrl": result["url"],
                "post": result["post"],
            })
        raise AdminError(400, "Unknown admin action.")
