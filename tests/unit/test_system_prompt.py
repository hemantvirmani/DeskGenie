"""Unit tests for resources/system_prompt.py — pure string construction."""

from datetime import datetime

import pytest
from resources.system_prompt import get_distillation_prompt, get_system_prompt


class TestGetSystemPrompt:
    def test_names_the_output_folder(self):
        assert "D:/Out {x}" in get_system_prompt("D:/Out {x}", "skills/", [])

    def test_says_what_day_it_is(self):
        assert f"Today is {datetime.now():%A, %Y-%m-%d}" in get_system_prompt("out", "skills/", [])

    def test_names_the_skills(self):
        prompt = get_system_prompt("out", "C:/Skills/", ["morning briefing", "weekly {cleanup}"])
        assert "C:/Skills/<name>.md" in prompt
        assert "All saved skills: morning briefing, weekly {cleanup}\n" in prompt

    def test_no_skills_yet(self):
        assert "All saved skills: none yet\n" in get_system_prompt("out", "skills/", [])


class TestGetDistillationPrompt:
    def test_required_header_present(self):
        prompt = get_distillation_prompt("some episodes", "some facts")
        assert "# What I know about you" in prompt

    def test_episodes_injected(self):
        prompt = get_distillation_prompt("Q: hello\nA: world", "")
        assert "Q: hello" in prompt
        assert "A: world" in prompt

    def test_existing_facts_injected(self):
        prompt = get_distillation_prompt("episodes", "- Prefers PDFs")
        assert "Prefers PDFs" in prompt

    def test_empty_existing_becomes_none_yet(self):
        prompt = get_distillation_prompt("episodes", "")
        assert "None yet." in prompt

    def test_none_existing_becomes_none_yet(self):
        # get_distillation_prompt uses `existing or "None yet."`
        prompt = get_distillation_prompt("episodes", None)
        assert "None yet." in prompt

    def test_returns_string(self):
        prompt = get_distillation_prompt("episodes", "facts")
        assert isinstance(prompt, str)

    def test_prompt_contains_rules_section(self):
        prompt = get_distillation_prompt("e", "f")
        assert "Rules" in prompt

    def test_output_format_section_present(self):
        prompt = get_distillation_prompt("e", "f")
        assert "Output format" in prompt
