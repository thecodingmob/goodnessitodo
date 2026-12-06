FROM python:3.12-slim

WORKDIR /app

COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt

COPY . .

# Most hosts tell the app which port to use through PORT. 8000 is the fallback.
ENV PORT=8000
EXPOSE 8000

# One worker keeps the spam limit accurate. The site is light, so one is plenty.
CMD ["sh", "-c", "gunicorn --chdir server --workers 1 --bind 0.0.0.0:${PORT:-8000} app:app"]
