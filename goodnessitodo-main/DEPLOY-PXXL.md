# Deploy on Pxxl App

This project has a Dockerfile at the top level, so Pxxl can build it from your GitHub repo.
Messages are stored in a PostgreSQL database on Pxxl, so they survive redeploys.

## 1. Create the database
In the Pxxl dashboard, create a new database and choose PostgreSQL.
Open it and copy its connection string, which looks like:

    postgresql://USER:PASSWORD@HOST:5432/DBNAME

If the page only shows separate values, build the string yourself from host, port,
user, password and database name. If the page offers an internal address for apps in the
same account, use that one.

## 2. Deploy the site
1. Put this folder on GitHub so that `Dockerfile`, `index.html` and the `server` folder
   are at the top level of the repository.
2. On pxxl.app, connect GitHub, choose the repository and deploy.
   If it asks how to build, pick the Dockerfile option. If it asks for a port, use 8000.

## 3. Add environment variables

    DATABASE_URL     the connection string from step 1
    ADMIN_PASSWORD   a long password of your choice (turns on the /admin inbox)
    TRUST_PROXY      1

Optional, to also get each message by email:

    SMTP_HOST        smtp.gmail.com
    SMTP_PORT        587
    SMTP_USER        you@gmail.com
    SMTP_PASSWORD    your Gmail App Password
    NOTIFY_EMAIL     you@gmail.com

## 4. Test
Redeploy, send a message from your live site, then open /admin and log in.
Any username works. The password is ADMIN_PASSWORD.

## If something fails
- Open the logs in the Pxxl dashboard. A database problem is printed there.
- If the database refuses the connection, try adding `?sslmode=require` to the end of
  DATABASE_URL, or use the internal address instead of the public one.
- If the email copy does not arrive, your messages are still saved and visible in /admin.
