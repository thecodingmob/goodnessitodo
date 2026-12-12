# Goodness Itodo — portfolio

Static HTML, CSS and JavaScript, plus Python serverless functions for the
contact form and a private admin page. Live at https://goodnessitodo.vercel.app

## Structure

- `index.html` — homepage: about, stack, projects, services, process, FAQ, contact form
- `blog.html` and `blog/` — blog index and posts
- `404.html` — branded not-found page
- `admin.html` — private admin at `/admin` for adding projects and blog posts
  (password-protected, `noindex`, not linked from the public site)
- `data/projects.json`, `data/posts.json` — source of truth for projects and
  blog posts; the homepage and blog render from these files, with the static
  cards in the HTML as a no-JS fallback that the admin regenerates on publish
- `css/style.css` — all public styles (plus font files and licence notes)
- `css/admin.css` — admin page styles
- `js/main.js` — contact form validation, project rendering/modal, scroller
- `js/blog.js` — blog post rendering and topic filters
- `js/admin.js` — admin page logic (no secrets in browser code or storage)
- `api/contact.py` — contact form backend; emails each message, stores nothing
- `api/admin.py` — admin backend; checks the password, then commits new
  content to GitHub server-side so Vercel redeploys automatically
- `feed.xml` — Atom feed for the blog (generated, see below)
- `sitemap.xml`, `robots.txt` — search engines (sitemap is generated)
- `tools/update_sitemap.py` — rebuilds `sitemap.xml`, `feed.xml` and the
  structured data in `blog.html` from the posts in `blog/`
- `tools/check_site.py` — lightweight checks (links, anchors, JSON-LD, XML, CSP, admin/data)
- `tools/test_admin.py` — admin backend tests with a mocked GitHub API
- `vercel.json` — security and caching headers
- `DEPLOY-VERCEL.md` — deployment notes

## Local development

Serve the folder with any static server, for example:

    python3 -m http.server 8000

The contact form posts to `/api/contact` and the admin page talks to
`/api/admin`; both only run on Vercel (or `vercel dev`). On a plain static
server the pages work but sending the form and logging in will fail; that is
expected.

Before committing, run:

(Only needed after hand-editing a blog post; the admin page keeps the
sitemap and feed up to date by itself.)

    python3 tools/update_sitemap.py
    python3 tools/check_site.py
    python3 tools/test_admin.py
    node --check js/main.js && node --check js/blog.js && node --check js/admin.js
    python3 -m py_compile api/contact.py api/admin.py tools/*.py

A GitHub Actions workflow (`.github/workflows/check.yml`) runs the site
checks on every push and pull request; `tools/check_site.py` also compiles
the Python backends, so the admin code is covered without editing the
workflow.

## Environment variables

Set these on Vercel (Project Settings > Environment Variables). Names only —
never commit real values:

    SMTP_HOST        mail server, e.g. smtp.gmail.com
    SMTP_PORT        587 (STARTTLS) or 465 (SSL)
    SMTP_USER        sending account
    SMTP_PASSWORD    app password for the sending account
    NOTIFY_EMAIL     where contact messages are delivered
    ALLOWED_ORIGINS  optional, comma-separated extra origins allowed to POST
                     to /api/contact and /api/admin (production, this
                     project's Vercel previews and localhost are allowed)

Admin variables (see DEPLOY-VERCEL.md for the full setup). The admin fails
closed — nobody can log in — until all three are set:

    ADMIN_PASSWORD        long, unique password for /admin (12+ characters)
    ADMIN_SESSION_SECRET  long random string (32+ characters) that signs
                          the login session cookie
    GITHUB_TOKEN          fine-grained GitHub token, this repository only,
                          Contents: read and write (nothing else)
    GITHUB_OWNER          optional, defaults to thecodingmob
    GITHUB_REPO           optional, defaults to goodnessitodo
    GITHUB_BRANCH         optional, defaults to main

## Fonts — licence warning

The fonts in `css/` (`Mograph.ttf`, `artifictrial-black.otf`) ship with
licence notes (`css/Befonts-License.txt`, `css/exFont-License.txt`) that say
**personal use only**. This site is used to attract paid client work, which
may fall outside a personal-use licence. Before relying on the site
commercially, either buy/confirm commercial licences that cover web
embedding, or replace both fonts with properly licensed ones. This is not
legal advice; it is a risk to remove deliberately.

## Admin page (`/admin`)

Log in at https://goodnessitodo.vercel.app/admin to add a project or a blog
post from your phone. Publishing commits the change to GitHub through
`api/admin.py` (the token stays on the server), and Vercel redeploys the site
automatically — give it about a minute, then refresh.

- Projects: title, category, description, details, live URL, image upload
  (JPG/PNG/WebP up to 1.5 MB) or image URL, tech tags, "what I did" lines.
- Blog posts: title, slug, date, topic, excerpt and a simple body format
  (`##` headings, `-` lists, `**bold**`, https links). The article page,
  sitemap, feed and structured data are generated for you.
- Adding only, for now. Editing or deleting still needs a code change.
- Security: password checked server-side, HttpOnly Secure SameSite=Strict
  session cookie with expiry, CSRF token plus origin allowlist, login
  throttling, strict validation and escaping. Never share the password or
  token, and rotate the token before it expires.
