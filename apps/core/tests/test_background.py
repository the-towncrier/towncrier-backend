import threading

from apps.core import background, sweeper

run_in_background = background.run_in_background


def test_background_work_runs_on_another_thread():
    done = threading.Event()
    threads = []

    def task(*, value):
        threads.append((threading.current_thread(), value))
        done.set()

    run_in_background(task, value=1)

    assert done.wait(timeout=5)
    [(thread, value)] = threads
    assert value == 1
    assert thread is not threading.current_thread()


def test_one_failing_cleanup_does_not_stop_the_others(monkeypatch):
    ran = []

    def broken():
        raise RuntimeError("down")

    monkeypatch.setattr(sweeper.stories, "fail_stale_story_generations", broken)
    monkeypatch.setattr(sweeper.stories, "run_queued_story_generations", lambda: ran.append("stories"))
    monkeypatch.setattr(sweeper.messaging, "send_queued_emails", lambda **_: ran.append("emails"))
    monkeypatch.setattr(sweeper.payments, "expire_overdue_subscriptions", lambda: ran.append("grace"))

    sweeper.sweep()

    assert ran == ["stories", "emails", "grace"]
