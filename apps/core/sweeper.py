"""Periodic clean-up, on its own thread in the web process (started in gunicorn.conf.py)."""

import logging
import threading
import time

from django.db import connection

from apps.messaging import services as messaging
from apps.payments import services as payments
from apps.stories import services as stories

# Often enough to matter, rare enough to let the Neon compute sleep in between.
SWEEP_INTERVAL_SECONDS = 15 * 60

logger = logging.getLogger(__name__)


def sweep() -> None:
    for task in (
        lambda: stories.fail_stale_story_generations(),
        lambda: stories.run_queued_story_generations(),
        lambda: messaging.send_queued_emails(limit=messaging.BACKGROUND_SEND_LIMIT),
        lambda: payments.expire_overdue_subscriptions(),
    ):
        try:
            task()
        except Exception:
            logger.exception("A clean-up task failed")


def start_sweeper() -> None:
    threading.Thread(target=_sweep_forever, daemon=True).start()


def _sweep_forever() -> None:
    while True:
        sweep()
        connection.close()
        time.sleep(SWEEP_INTERVAL_SECONDS)
