from __future__ import annotations

import os
from pathlib import Path

from codefixer.config import Config


def test_from_env_missing_key():
    """Should raise ValueError when ANTHROPIC_API_KEY is empty."""
    c = Config(anthropic_api_key="")
    try:
        c.validate()
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "ANTHROPIC_API_KEY" in str(e)


def test_from_env_valid():
    """Should create config from env vars."""
    os.environ["ANTHROPIC_API_KEY"] = "sk-test-123"
    try:
        c = Config.from_env()
        assert c.anthropic_api_key == "sk-test-123"
    finally:
        del os.environ["ANTHROPIC_API_KEY"]


def test_config_defaults():
    """Default config values should be sensible."""
    c = Config(anthropic_api_key="sk-test")
    assert c.max_iterations == 5
    assert c.quality_gate_threshold == 70.0
    assert c.execution_timeout_seconds == 30
    assert c.cleanup_temp_files is True


def test_config_validation():
    """Config should validate critical fields."""
    c = Config(anthropic_api_key="sk-test", max_iterations=0)
    try:
        c.validate()
        assert False
    except ValueError:
        pass

    c2 = Config(anthropic_api_key="sk-test", execution_timeout_seconds=0)
    try:
        c2.validate()
        assert False
    except ValueError:
        pass


def test_config_env_prefix(tmp_path, monkeypatch):
    """CODEFAIL_* env vars should be respected."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-key")
    monkeypatch.setenv("CODEFAIL_MAX_ITERATIONS", "3")
    monkeypatch.setenv("CODEFAIL_TIMEOUT", "15")

    c = Config.from_env()
    assert c.max_iterations == 3
    assert c.execution_timeout_seconds == 15
