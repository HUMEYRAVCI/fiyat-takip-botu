import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import scheduler


def test_schedule_runs_job():
    calls = []
    sched = scheduler.build_schedule(1, "minutes", demo=True, runner=lambda demo: calls.append(demo))
    assert len(sched.get_jobs()) == 1
    sched.run_all()
    assert calls == [True]


def test_schedule_plural_unit_for_interval_greater_than_one():
    sched = scheduler.build_schedule(6, "hours", runner=lambda demo: None)
    assert sched.get_jobs()[0].interval == 6


def test_error_in_job_does_not_stop_scheduler():
    def broken(demo):
        raise RuntimeError("site çöktü")

    sched = scheduler.build_schedule(1, "hours", runner=broken)
    sched.run_all()  # hata fırlatmamalı


def test_invalid_unit_or_interval():
    with pytest.raises(ValueError):
        scheduler.build_schedule(1, "weeks")
    with pytest.raises(ValueError):
        scheduler.build_schedule(0, "hours")
