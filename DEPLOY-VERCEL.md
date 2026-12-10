# Deploy on Vercel

The site is static HTML, CSS and JS. The contact form is a Python function in `api/contact.py`,
which Vercel runs automatically. Messages are not stored: each one is emailed to you.

## 1. Push to GitHub
Keep `index.html`, `blog.html`, `api/`, `css/`, `js/` and `img/` at the top level of the repository.

## 2. Import on Vercel
Choose the repository. No build command or output folder is needed.

## 3. Add environment variables (Project Settings > Environment Variables)

    SMTP_HOST        smtp.gmail.com
    SMTP_PORT        587
    SMTP_USER        you@gmail.com
    SMTP_PASSWORD    your Gmail App Password
    NOTIFY_EMAIL     you@gmail.com

Never put these values in a file in the repository.

## 4. Test
Redeploy, then send a message from the live contact form. A page loading does not prove the
backend works, so always test the form itself.

## If something fails
- Open the function logs in the Vercel dashboard. Email errors are printed there.
- A 502 from the form means the email could not be sent. Check the SMTP variables.
