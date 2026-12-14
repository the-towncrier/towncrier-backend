import logging
import time

from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections

from apps.stories import services

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "End stuck story jobs (refunding their token) and run queued ones. "
        "Run once (a scheduled job) or with --watch (local development, where Cloud Tasks is not set up)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Keep running, checking the queue every few seconds.")
        parser.add_argument("--interval", type=int, default=3, help="Seconds between checks with --watch.")

    def handle(self, *args, watch, interval, **options):
        if not watch:
            self._run()
            return
        while True:
            try:
                handled = self._run()
            except DatabaseError:
                # A dropped connection or network blip shouldn't end the watcher; try again on the next round.
                logger.exception("Could not reach the database; retrying in %s seconds", interval)
                close_old_connections()
                handled = 0
            if not handled:
                time.sleep(interval)

    def _run(self) -> int:
        stale = services.fail_stale_story_generations()
        ran = services.run_queued_story_generations()
        if stale or ran:
            self.stdout.write(f"Ended {stale} stuck and ran {ran} queued story job(s).")
        return ran
