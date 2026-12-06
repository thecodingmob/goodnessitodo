# Portfolio backend

A small Flask app that serves your site and handles the contact form.

What it does:
- Saves every message from the form into a local database (`messages.db`)
- Emails you a copy (optional, needs the SMTP settings below)
- Shows all messages on a password-protected page at `/admin`
- Blocks spam with a hidden trap field and a limit of 5 messages per visitor every 10 minutes

Folder layout (keep it exactly like this):

    MyPortfolio/
      index.html  blog.html  css/  js/  img/
      server/
        app.py  requirements.txt  settings-example.txt

## Deploy on PythonAnywhere (works from a phone browser)

1. Create a free account at pythonanywhere.com.
2. Open the Files tab, upload `MyPortfolio.zip`, then open a Bash console and run:
       unzip MyPortfolio.zip
       pip install --user flask
3. Open the Web tab, choose "Add a new web app", pick "Manual configuration" and Python 3.10 or newer.
4. On the same page, open the WSGI configuration file, delete what is inside and paste this
   (replace YOURNAME, and choose your own password):

       import os, sys
       path = '/home/YOURNAME/MyPortfolio/server'
       if path not in sys.path:
           sys.path.insert(0, path)

       os.environ['ADMIN_PASSWORD'] = 'choose-a-long-password'
       # Optional email copy of each message (see settings-example.txt):
       # os.environ['SMTP_HOST'] = 'smtp.gmail.com'
       # os.environ['SMTP_USER'] = 'you@gmail.com'
       # os.environ['SMTP_PASSWORD'] = 'your-gmail-app-password'
       # os.environ['NOTIFY_EMAIL'] = 'you@gmail.com'

       from app import app as application

5. Press the green Reload button. Your site is live at `YOURNAME.pythonanywhere.com`.
6. Send a test message from the contact form, then open `YOURNAME.pythonanywhere.com/admin`.
   Any username works, the password is the one you set.

If the email copy does not arrive, your messages are still saved and visible in `/admin`.

## Run it on your computer

    cd server
    pip install -r requirements.txt
    python app.py

Open http://localhost:5000

## If the site is hosted somewhere else

If your HTML is on Netlify, GitHub Pages or similar and only the backend is here:
1. In `js/main.js`, set `API_URL` to the full address, for example
   `https://YOURNAME.pythonanywhere.com/api/contact`
2. Set the environment variable `ALLOWED_ORIGIN` to your site address, for example
   `https://yourname.netlify.app`

## Good to know

- `messages.db` is created automatically the first time the app runs. Back it up if the messages matter.
- The rate limit is kept in memory, so it resets when the app reloads.
- Only `index.html`, `blog.html` and the `css`, `js` and `img` folders are public.
  The `server` folder, your database and your passwords are never served.
