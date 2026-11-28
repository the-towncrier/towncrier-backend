import os

# Cloud Run injects PORT.
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
# Threads, not processes: most requests wait on Supabase, Gemini or Resend.
worker_class = "gthread"
workers = int(os.environ.get("GUNICORN_WORKERS", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "8"))
# Gemini story synthesis can take ~55s.
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "90"))
accesslog = "-"
errorlog = "-"
