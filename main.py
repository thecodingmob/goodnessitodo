"""Start the site. Pxxl (and many hosts) run this with: python main.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = os.environ.get("PORT", "8000")

try:
    import gunicorn  # noqa: F401  (the proper production server)
except ImportError:
    sys.path.insert(0, HERE)
    from app import app
    app.run(host="0.0.0.0", port=int(PORT))
else:
    os.execv(sys.executable, [
        sys.executable, "-m", "gunicorn",
        "--chdir", HERE,
        "--workers", "1",
        "--bind", f"0.0.0.0:{PORT}",
        "app:app",
    ])
