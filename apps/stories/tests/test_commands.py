from django.core.management import call_command

from apps.stories.management.commands import run_story_generations as command


def test_one_run_ends_stuck_jobs_before_running_queued_ones(monkeypatch):
    calls = []
    monkeypatch.setattr(command.services, "fail_stale_story_generations", lambda: calls.append("stale") or 1)
    monkeypatch.setattr(command.services, "run_queued_story_generations", lambda: calls.append("queued") or 2)

    call_command("run_story_generations")

    assert calls == ["stale", "queued"]
