import logging
import time

from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections

from apps.messaging import services

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Send queued broadcast emails. Run once (a scheduled job) or with --watch (local development)."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Keep running, checking the queue every few seconds.")
        parser.add_argument("--interval", type=int, default=5, help="Seconds between checks with --watch.")

    def handle(self, *args, watch, interval, **options):
        if not watch:
            self._send()
            return
        while True:
            try:
                handled = self._send()
            except DatabaseError:
                # A dropped connection or network blip shouldn't end the watcher; try again on the next round.
                logger.exception("Could not reach the database; retrying in %s seconds", interval)
                close_old_connections()
                handled = 0
            if not handled:
                time.sleep(interval)

    def _send(self) -> int:
        handled = services.send_queued_emails()
        if handled:
            self.stdout.write(f"Handled {handled} queued email(s).")
        return handled
