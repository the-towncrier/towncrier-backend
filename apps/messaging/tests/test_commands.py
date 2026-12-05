import pytest
from django.core.management import call_command
from django.db import OperationalError

from apps.messaging.management.commands import send_queued_emails as command


class StopWatchingError(Exception):
    pass


def test_the_watcher_keeps_going_after_a_database_error(monkeypatch):
    results = iter([OperationalError("failed to resolve host"), 2, StopWatchingError()])

    def send_once():
        result = next(results)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(command.services, "send_queued_emails", send_once)
    monkeypatch.setattr(command.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(command, "close_old_connections", lambda: None)

    with pytest.raises(StopWatchingError):
        call_command("send_queued_emails", "--watch")
