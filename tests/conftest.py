"""Shared fixtures. Every test runs against a stubbed LLM so the suite is
deterministic, offline and free."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import config  # noqa: E402


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Point the session store at a throwaway database for every test."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    from src import store

    monkeypatch.setattr(store, "_initialised", False)
    store._cache.clear()
    store.init()
    yield
    store._cache.clear()


class FakeLLM:
    """Scripted responses keyed by a marker found in the prompt."""

    def __init__(self):
        self.calls = []
        self.responses = {}

    def register(self, marker: str, response):
        self.responses[marker] = response

    def complete_json(self, prompt, **kwargs):
        self.calls.append(prompt)
        for marker, response in self.responses.items():
            if marker in prompt:
                return response(prompt) if callable(response) else dict(response)
        return {}


@pytest.fixture
def fake_llm(monkeypatch):
    from src import evaluator, interview, llm, planner, report

    fake = FakeLLM()
    for module in (planner, evaluator, interview, report):
        monkeypatch.setattr(module.llm, "complete_json", fake.complete_json, raising=False)
    monkeypatch.setattr(llm, "complete_json", fake.complete_json)
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    return fake
