# Deploy on Vercel

The site is static HTML, CSS and JS. The contact form is a Python function in `api/contact.py`
and the private admin page uses `api/admin.py`; Vercel runs both automatically.
Contact messages are not stored: each one is emailed to you. Security and caching
headers come from `vercel.json`; there is no build step.

## 1. Push to GitHub
Keep `index.html`, `blog.html`, `admin.html`, `404.html`, `feed.xml`, `sitemap.xml`,
`robots.txt`, `vercel.json`, `api/`, `blog/`, `css/`, `data/`, `js/`, `img/` and
`tools/` at the top level of the repository. (`tools/` is only used locally;
Vercel ignores it.)

Before pushing a hand-edited blog post, rebuild the sitemap, feed and structured data
(posts added through `/admin` do this automatically):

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
    ALLOWED_ORIGINS  optional: extra origins allowed to POST to /api/contact
                     and /api/admin, comma-separated. Production, this
                     project's Vercel preview domains and localhost are
                     already allowed.

Never put these values in a file in the repository, and never send them in a chat.

## 3b. Switch on the admin page (`/admin`)

The admin will not work until these are set — login fails closed before that.
Do this once, after the admin code is merged and deployed:

1. Create a fine-grained GitHub token: GitHub > Settings > Developer settings >
   Personal access tokens > Fine-grained tokens > Generate new token.
   - Repository access: **Only select repositories** > `thecodingmob/goodnessitodo`.
   - Permissions: **Contents: Read and write**. Leave everything else as
     "No access".
   - Expiration: set one (for example 90 days) and note the date somewhere
     safe; create a fresh token before it expires and update Vercel.
   - Copy the token once, straight into Vercel in the next step. Do not paste
     it into a file, a chat or an email.
2. In Vercel (Project Settings > Environment Variables) add, for
   **Production** (and Preview too, if you want to test the admin on preview
   deployments — note previews would then also be able to publish):
       ADMIN_PASSWORD        a long, unique password (12+ characters) that
                             you do not use anywhere else
       ADMIN_SESSION_SECRET  a long random string (32+ characters); a
                             password manager can generate one
       GITHUB_TOKEN          the fine-grained token from step 1
   Optional overrides, only if the repository moves:
       GITHUB_OWNER / GITHUB_REPO / GITHUB_BRANCH
       (defaults: thecodingmob / goodnessitodo / main)
3. Redeploy (Deployments > latest > Redeploy) so the variables take effect.
4. Visit https://goodnessitodo.vercel.app/admin and log in. Add a test
   project or post, wait about a minute for Vercel to redeploy, and check it
   appears on the site. The admin shows a link to the GitHub commit it made.

Security notes:
- The GitHub token never reaches the browser; only `api/admin.py` uses it.
- Sessions use an HttpOnly, Secure, SameSite=Strict cookie that expires
  after 12 hours; publishing also needs a CSRF token and an allowlisted origin.
- If the password or token is ever shared or leaked, change the password and
  revoke/regenerate the token immediately, then redeploy.
- Project images are limited to 1.5 MB (JPG/PNG/WebP). Compress big
  screenshots before uploading.

## 4. Test
Redeploy, then send a message from the live contact form. A page loading does not prove the
backend works, so always test the form itself. Also check a made-up URL shows the branded
404 page, that the response headers include the Content-Security-Policy from
`vercel.json`, and that `/admin` asks for a password (or shows the setup message
until the admin variables are set).

## Spam and login attempts
The contact form has a honeypot field and a minimum time-to-submit check, but no
rate limiting or CAPTCHA. The admin login has a best-effort in-memory throttle and
a delay on failure, which slows guessing but is not a hard guarantee across
serverless instances. If abuse becomes a problem, add Vercel Firewall rate
limiting for `/api/contact` and `/api/admin`.

## If something fails
- Open the function logs in the Vercel dashboard. Email errors are printed there.
- A 502 from the form means the email could not be sent. Check the SMTP variables.
- A 403 from the form means the page origin is not allowlisted. Check `ALLOWED_ORIGINS`
  if you have moved to a custom domain.
- The admin says setup is needed: one of `ADMIN_PASSWORD`, `ADMIN_SESSION_SECRET`
  or `GITHUB_TOKEN` is missing (or too short). Set it and redeploy.
- Publishing from the admin fails: check the function logs. An expired or
  under-permissioned GitHub token is the usual cause; regenerate it with
  Contents read/write on this repository only.
