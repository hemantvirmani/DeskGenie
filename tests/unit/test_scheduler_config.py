"""Unit tests for utils/scheduler/scheduler.py — no APScheduler started."""

import pytest
from unittest.mock import MagicMock, mock_open, patch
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
        assert "run_task_file" in ACTION_REGISTRY

    def test_registry_values_are_callable(self):
        from utils.scheduler.actions import ACTION_REGISTRY
        for action in ACTION_REGISTRY.values():
            assert callable(action)

    def test_run_task_file_missing_key_skips_job(self):
        """Job with action=run_task_file but no taskFile key is not registered."""
        jobs = [{"id": "j1", "enabled": True, "trigger": "interval", "minutes": 60, "action": "run_task_file"}]
        sched = MagicMock()
        sched.add_job = MagicMock()
        with patch("utils.user_config.get_scheduler_config", return_value={"jobs": jobs}):
            load_jobs(sched)
        sched.add_job.assert_not_called()

    def _mock_agents_mod(self):
        """Return a sys.modules stub that prevents importing the real agents chain."""
        mock_agent_instance = MagicMock(return_value="ok")
        mock_agent_class = MagicMock(return_value=mock_agent_instance)
        mock_mod = MagicMock()
        mock_mod.DeskGenieAgent = mock_agent_class
        return mock_mod, mock_agent_instance

    def _mock_memory(self):
        """Return a MemoryManager stub with one past episode and one user fact."""
        mock_mm = MagicMock()
        mock_mm.build_context.return_value = ("old episode", "Lives in Springfield")
        return mock_mm

    def _run_steps(self, answers):
        """Run a task file with one step per answer; return the kwargs each agent call received."""
        import sys
        from utils.scheduler.actions import _action_run_task_file
        mock_mod, mock_agent_instance = self._mock_agents_mod()
        remaining = iter(answers)
        seen = []

        def fake_agent(question, **kwargs):
            # Snapshot the history: the action keeps appending to the same list.
            seen.append({**kwargs, "chat_history": list(kwargs["chat_history"])})
            return next(remaining)

        mock_agent_instance.side_effect = fake_agent
        content = "".join(f"step {i}\n" for i in range(len(answers)))
        with patch("os.path.isfile", return_value=True), \
             patch("builtins.open", mock_open(read_data=content)), \
             patch("utils.memory.MemoryManager", return_value=self._mock_memory()), \
             patch("utils.chat_storage.save_scheduled_run") as self.saved, \
             patch.dict(sys.modules, {"agents.agents": mock_mod}):
            _action_run_task_file("/some/morning_briefing.md")
        return seen

    def test_run_task_file_saves_the_answers_as_a_chat(self):
        self._run_steps(["news", "Error: boom"])
        self.saved.assert_called_once_with("Morning briefing", [
            {"user": "step 0", "assistant": "news"}, {"user": "step 1", "assistant": "Error: boom"}])

    def test_run_task_file_later_steps_see_earlier_answers(self):
        seen = self._run_steps(["news", "weather", "saved"])
        assert seen[0]["chat_history"] == []
        assert seen[2]["chat_history"] == [
            {"user": "step 0", "assistant": "news"},
            {"user": "step 1", "assistant": "weather"},
        ]

    def test_run_task_file_passes_user_facts_but_not_episodes(self):
        seen = self._run_steps(["news", "weather"])
        for kwargs in seen:
            assert kwargs["semantic_context"] == "Lives in Springfield"
            assert "episodic_context" not in kwargs

    def test_run_task_file_reports_failed_step_and_continues(self, capsys):
        from resources.log_strings import SchedulerMessages as SM
        seen = self._run_steps(["news", "Error: Agent failed - boom", "saved"])
        out = capsys.readouterr().out
        assert len(seen) == 3
        assert SM.TASK_FILE_STEP_FAILED.format(step="step 1", error="Error: Agent failed - boom") in out
        assert SM.TASK_FILE_DONE_WITH_ERRORS.format(failed=1, total=3, path="/some/morning_briefing.md") in out
        assert SM.TASK_FILE_DONE.format(path="/some/morning_briefing.md") not in out

    def test_run_task_file_reports_success(self, capsys):
        from resources.log_strings import SchedulerMessages as SM
        self._run_steps(["news", "saved"])
        assert SM.TASK_FILE_DONE.format(path="/some/morning_briefing.md") in capsys.readouterr().out

    def test_run_task_file_file_not_found_returns_early(self):
        import sys
        from utils.scheduler.actions import _action_run_task_file
        mock_mod, mock_agent_instance = self._mock_agents_mod()
        with patch("os.path.isfile", return_value=False), \
             patch.dict(sys.modules, {"agents.agents": mock_mod}):
            _action_run_task_file("/nonexistent/task.md")
        mock_agent_instance.assert_not_called()

    def test_run_task_file_empty_file_returns_early(self):
        import sys
        from utils.scheduler.actions import _action_run_task_file
        mock_mod, mock_agent_instance = self._mock_agents_mod()
        with patch("os.path.isfile", return_value=True), \
             patch("builtins.open", mock_open(read_data="# Heading\n\n")), \
             patch.dict(sys.modules, {"agents.agents": mock_mod}):
            _action_run_task_file("/some/task.md")
        mock_agent_instance.assert_not_called()

    def test_run_task_file_calls_agent_for_each_step(self):
        import sys
        from utils.scheduler.actions import _action_run_task_file
        task_content = "# Morning Briefing\n\nSearch for today's news\nSave results to Desktop\n"
        mock_mod, mock_agent_instance = self._mock_agents_mod()
        with patch("os.path.isfile", return_value=True), \
             patch("builtins.open", mock_open(read_data=task_content)), \
             patch("utils.memory.MemoryManager", return_value=self._mock_memory()), \
             patch.dict(sys.modules, {"agents.agents": mock_mod}):
            _action_run_task_file("/some/task.md")
        assert mock_agent_instance.call_count == 2
        calls = [c.args[0] for c in mock_agent_instance.call_args_list]
        assert "Search for today's news" in calls
        assert "Save results to Desktop" in calls

    def test_run_task_file_expands_tilde(self):
        import sys
        from utils.scheduler.actions import _action_run_task_file
        mock_mod, _ = self._mock_agents_mod()
        with patch("os.path.isfile", return_value=False) as mock_isfile, \
             patch.dict(sys.modules, {"agents.agents": mock_mod}):
            _action_run_task_file("~/tasks/task.md")
        checked_path = mock_isfile.call_args.args[0]
        assert not checked_path.startswith("~")
