"""Slow work runs on a thread inside the web process. Every job is a database row first, so the sweeper can
recover whatever a restart interrupts."""

import logging
import threading

from django.db import connection

logger = logging.getLogger(__name__)


def run_in_background(task, **kwargs) -> None:
    threading.Thread(target=_run, args=(task, kwargs), daemon=True).start()


def _run(task, kwargs) -> None:
    try:
        task(**kwargs)
    except Exception:
        logger.exception("Background task %s failed", task.__name__)
    finally:
        # Each thread has its own database connection, which nothing else would close.
        connection.close()
