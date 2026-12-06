# Portfolio on Pxxl App

Everything sits at the top level of the repository:

    index.html  blog.html  css/  js/  img/
    app.py  main.py  requirements.txt

Pxxl detects Flask, installs requirements.txt and starts `python main.py`.

## Environment variables (Pxxl project settings)

    ADMIN_PASSWORD   a long password of your choice (turns on /admin)
    TRUST_PROXY      1

Optional email copy of each message:

    SMTP_HOST        smtp.gmail.com
    SMTP_PORT        587
    SMTP_USER        you@gmail.com
    SMTP_PASSWORD    your Gmail App Password
    NOTIFY_EMAIL     you@gmail.com

Optional, if you ever get a PostgreSQL database:

    DATABASE_URL     postgresql://USER:PASSWORD@HOST:5432/DBNAME

Without DATABASE_URL, messages go in a local file that may be erased on redeploy,
so set up the email variables too. Redeploy after changing variables.

## Test
Send a message from the contact form, then open /admin (any username, your password).
