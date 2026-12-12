# Deploy on Vercel

The site is static HTML, CSS and JS. The contact form is a Python function in `api/contact.py`,
which Vercel runs automatically. Messages are not stored: each one is emailed to you.
Security and caching headers come from `vercel.json`; there is no build step.

## 1. Push to GitHub
Keep `index.html`, `blog.html`, `404.html`, `feed.xml`, `sitemap.xml`, `robots.txt`,
`vercel.json`, `api/`, `blog/`, `css/`, `js/`, `img/` and `tools/` at the top level of
the repository. (`tools/` is only used locally; Vercel ignores it.)

Before pushing a new or edited blog post, rebuild the sitemap, feed and structured data:

    python3 tools/update_sitemap.py
    python3 tools/check_site.py

## 2. Import on Vercel
Choose the repository. No build command or output folder is needed.

## 3. Add environment variables (Project Settings > Environment Variables)

    SMTP_HOST        smtp.gmail.com
    SMTP_PORT        587
    SMTP_USER        you@gmail.com
    SMTP_PASSWORD    your Gmail App Password
    NOTIFY_EMAIL     you@gmail.com
    ALLOWED_ORIGINS  optional: extra origins allowed to POST to /api/contact,
                     comma-separated. Production, this project's Vercel preview
                     domains and localhost are already allowed.

Never put these values in a file in the repository.

## 4. Test
Redeploy, then send a message from the live contact form. A page loading does not prove the
backend works, so always test the form itself. Also check a made-up URL shows the branded
404 page, and that the response headers include the Content-Security-Policy from
`vercel.json`.

## Spam
The form has a honeypot field and a minimum time-to-submit check, but no rate limiting
or CAPTCHA. If spam becomes a problem, add Vercel Firewall rate limiting for
`/api/contact` or a Turnstile check. Do not rely on in-memory counters in the function.

## If something fails
- Open the function logs in the Vercel dashboard. Email errors are printed there.
- A 502 from the form means the email could not be sent. Check the SMTP variables.
- A 403 from the form means the page origin is not allowlisted. Check `ALLOWED_ORIGINS`
  if you have moved to a custom domain.
