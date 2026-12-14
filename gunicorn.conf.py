"""
Gunicorn settings (read automatically by `gunicorn wsgi:app`).

Sized for a free hosting plan (about 0.5 GB of RAM per service): one worker
process (~125 MB) with several threads, so slow requests (AI answers, the
Career Agent) do not block other visitors. Change it without editing code:

    WEB_CONCURRENCY   worker processes (default 1)
    GUNICORN_THREADS  threads per worker (default 4)
"""

import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
workers = int(os.getenv("WEB_CONCURRENCY", "1"))
threads = int(os.getenv("GUNICORN_THREADS", "4"))
worker_class = "gthread"
timeout = 120
graceful_timeout = 30
