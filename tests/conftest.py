from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from codefixer.config import Config
from codefixer.llm.client import AnthropicClient
from codefixer.models import CodeFile


@pytest.fixture
def config() -> Config:
    return Config(anthropic_api_key="sk-test-fake-key")


@pytest.fixture
def temp_workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


@pytest.fixture
def mock_llm(mocker) -> MagicMock:
    """Mock AnthropicClient so no real API calls are made."""
    mock = MagicMock(spec=AnthropicClient)
    mock.generate.return_value = "```python\ndef hello():\n    return 'world'\n```"
    mock.generate_with_thinking.return_value = (
        "```diagnosis\nerror_type: runtime_error\ndescription: NameError: x is not defined\nconfidence: 0.9\n```\n```python\ndef hello():\n    x = 1\n    return str(x)\n```",
        "Let me trace through the code...",
    )
    mock.model = "claude-test"
    return mock


@pytest.fixture
def sample_code() -> list[CodeFile]:
    return [CodeFile(path="module.py", content="def add(a, b): return a + b")]


@pytest.fixture
def sample_tests() -> list[CodeFile]:
    return [
        CodeFile(
            path="test_module.py",
            content="from module import add\n\ndef test_add():\n    assert add(1, 2) == 3\n\ndef test_add_negative():\n    assert add(-1, 1) == 0",
        )
    ]
