# Goodness Itodo — portfolio

Static HTML, CSS and JavaScript, plus one Python serverless function for the
contact form. Live at https://goodnessitodo.vercel.app

## Structure

- `index.html` — homepage: about, stack, projects, services, process, FAQ, contact form
- `blog.html` and `blog/` — blog index and posts
- `404.html` — branded not-found page
- `css/style.css` — all styles (plus the font files and their licence notes)
- `js/main.js` — contact form validation, project modal, services scroller
- `js/blog.js` — blog topic filters (hidden until there are at least two topics)
- `api/contact.py` — contact form backend; emails each message, stores nothing
- `feed.xml` — Atom feed for the blog (generated, see below)
- `sitemap.xml`, `robots.txt` — search engines (sitemap is generated)
- `tools/update_sitemap.py` — rebuilds `sitemap.xml`, `feed.xml` and the
  structured data in `blog.html` from the posts in `blog/`
- `tools/check_site.py` — lightweight checks (links, anchors, JSON-LD, XML, CSP)
- `vercel.json` — security and caching headers
- `DEPLOY-VERCEL.md` — deployment notes

## Local development

Serve the folder with any static server, for example:

    python3 -m http.server 8000

The contact form posts to `/api/contact`, which only runs on Vercel (or
`vercel dev`). On a plain static server the pages work but sending the form
will fail; that is expected.

Before committing, run:

    python3 tools/update_sitemap.py   # after adding/editing a blog post
    python3 tools/check_site.py
    node --check js/main.js && node --check js/blog.js
    python3 -m py_compile api/contact.py tools/update_sitemap.py tools/check_site.py

A GitHub Actions workflow running the same checks is ready to add at
`.github/workflows/check.yml`; it needs an account with workflows permission
to commit it (the Muse GitHub App does not have that permission).

## Environment variables

Set these on Vercel (Project Settings > Environment Variables). Names only —
never commit real values:

    SMTP_HOST        mail server, e.g. smtp.gmail.com
    SMTP_PORT        587 (STARTTLS) or 465 (SSL)
    SMTP_USER        sending account
    SMTP_PASSWORD    app password for the sending account
    NOTIFY_EMAIL     where contact messages are delivered
    ALLOWED_ORIGINS  optional, comma-separated extra origins allowed to POST
                     to /api/contact (production, this project's Vercel
                     previews and localhost are already allowed)

## Fonts — licence warning

The fonts in `css/` (`Mograph.ttf`, `artifictrial-black.otf`) ship with
licence notes (`css/Befonts-License.txt`, `css/exFont-License.txt`) that say
**personal use only**. This site is used to attract paid client work, which
may fall outside a personal-use licence. Before relying on the site
commercially, either buy/confirm commercial licences that cover web
embedding, or replace both fonts with properly licensed ones. This is not
legal advice; it is a risk to remove deliberately.
