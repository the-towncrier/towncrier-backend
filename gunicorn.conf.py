import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
worker_class = "gthread"
workers = int(os.environ.get("GUNICORN_WORKERS", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "8"))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "90"))
accesslog = "-"
errorlog = "-"


def post_worker_init(worker):
    # Imported here: Django is only set up once the worker has loaded the app.
    from apps.core.sweeper import start_sweeper

    start_sweeper()
