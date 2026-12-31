"""Unit tests for utils/scheduler/scheduler.py — no APScheduler started."""

import pytest
from unittest.mock import MagicMock, patch
from utils.scheduler.scheduler import _build_trigger, load_jobs


class TestBuildTrigger:
    def test_interval_minutes(self):
        job = {"trigger": "interval", "minutes": 60}
        trigger = _build_trigger(job)
        assert trigger is not None
        assert trigger.__class__.__name__ == "IntervalTrigger"

    def test_interval_hours(self):
        job = {"trigger": "interval", "hours": 2}
        trigger = _build_trigger(job)
        assert trigger is not None

    def test_interval_multiple_units(self):
        job = {"trigger": "interval", "hours": 1, "minutes": 30}
        trigger = _build_trigger(job)
        assert trigger is not None

    def test_interval_no_time_units_returns_none(self):
        job = {"trigger": "interval"}
        assert _build_trigger(job) is None

    def test_cron_trigger(self):
        job = {"trigger": "cron", "hour": "0", "minute": "0"}
        trigger = _build_trigger(job)
        assert trigger is not None
        assert trigger.__class__.__name__ == "CronTrigger"

    def test_cron_empty_kwargs(self):
        # cron with no time fields — APScheduler accepts this (runs every second)
        job = {"trigger": "cron"}
        trigger = _build_trigger(job)
        assert trigger is not None

    def test_unknown_trigger_returns_none(self):
        job = {"trigger": "webhook"}
        assert _build_trigger(job) is None

    def test_missing_trigger_key_returns_none(self):
        job = {}
        assert _build_trigger(job) is None


class TestLoadJobs:
    def _make_scheduler(self):
        s = MagicMock()
        s.add_job = MagicMock()
        return s

    def test_disabled_job_not_registered(self):
        jobs = [{"id": "j1", "enabled": False, "trigger": "interval", "minutes": 60, "action": "distill_memory"}]
        sched = self._make_scheduler()
        with patch("utils.user_config.get_scheduler_config", return_value={"jobs": jobs}):
            load_jobs(sched)
        sched.add_job.assert_not_called()

    def test_unknown_action_skipped(self):
        jobs = [{"id": "j1", "enabled": True, "trigger": "interval", "minutes": 60, "action": "no_such_action"}]
        sched = self._make_scheduler()
        with patch("utils.user_config.get_scheduler_config", return_value={"jobs": jobs}):
            load_jobs(sched)
        sched.add_job.assert_not_called()

    def test_unknown_trigger_skipped(self):
        jobs = [{"id": "j1", "enabled": True, "trigger": "webhook", "action": "distill_memory"}]
        sched = self._make_scheduler()
        with patch("utils.user_config.get_scheduler_config", return_value={"jobs": jobs}):
            load_jobs(sched)
        sched.add_job.assert_not_called()

    def test_valid_job_registered(self):
        jobs = [{"id": "j1", "enabled": True, "trigger": "interval", "minutes": 60, "action": "distill_memory"}]
        sched = self._make_scheduler()
        with patch("utils.user_config.get_scheduler_config", return_value={"jobs": jobs}):
            load_jobs(sched)
        sched.add_job.assert_called_once()
        call_kwargs = sched.add_job.call_args
        assert call_kwargs.kwargs["id"] == "j1"

    def test_empty_jobs_list(self):
        sched = self._make_scheduler()
        with patch("utils.user_config.get_scheduler_config", return_value={"jobs": []}):
            load_jobs(sched)
        sched.add_job.assert_not_called()

    def test_mixed_jobs(self):  # noqa: E303
        """One valid, one disabled, one unknown action — only one registered."""
        jobs = [
            {"id": "good", "enabled": True, "trigger": "interval", "minutes": 30, "action": "distill_memory"},
            {"id": "off", "enabled": False, "trigger": "interval", "minutes": 60, "action": "distill_memory"},
            {"id": "bad", "enabled": True, "trigger": "interval", "minutes": 10, "action": "bogus"},
        ]
        sched = self._make_scheduler()
        with patch("utils.user_config.get_scheduler_config", return_value={"jobs": jobs}):
            load_jobs(sched)
        assert sched.add_job.call_count == 1


# ---------------------------------------------------------------------------
# utils/scheduler/actions.py
# ---------------------------------------------------------------------------

class TestSchedulerActions:
    def test_action_distill_calls_run_distillation(self):
        from utils.scheduler.actions import _action_distill_memory
        mock_mm = MagicMock()
        with patch("utils.memory.MemoryManager", return_value=mock_mm):
            _action_distill_memory()
        mock_mm.run_distillation.assert_called_once()

    def test_action_prune_calls_run_pruning(self):
        from utils.scheduler.actions import _action_prune_memory
        mock_mm = MagicMock()
        with patch("utils.memory.MemoryManager", return_value=mock_mm):
            _action_prune_memory()
        mock_mm.run_pruning.assert_called_once()

    def test_registry_contains_expected_keys(self):
        from utils.scheduler.actions import ACTION_REGISTRY
        assert "distill_memory" in ACTION_REGISTRY
        assert "prune_memory" in ACTION_REGISTRY

    def test_registry_values_are_callable(self):
        from utils.scheduler.actions import ACTION_REGISTRY
        for action in ACTION_REGISTRY.values():
            assert callable(action)
