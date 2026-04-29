from __future__ import annotations

import json

from codefixer.agents.review_agent import ReviewAgent
from codefixer.models import CodeFile


def _make_review_response(score: float = 85.0) -> str:
    data = {
        "overall_score": score,
        "dimensions": [
            {
                "name": "complexity",
                "score": 80.0,
                "issues": ["Deep nesting"],
                "suggestions": ["Flatten loops"],
            },
            {
                "name": "style",
                "score": 90.0,
                "issues": [],
                "suggestions": [],
            },
            {
                "name": "best_practices",
                "score": 85.0,
                "issues": [],
                "suggestions": ["Add type hints"],
            },
            {
                "name": "documentation",
                "score": 70.0,
                "issues": ["Missing docstrings"],
                "suggestions": ["Add docstrings"],
            },
        ],
        "summary": "Solid code with room for improvement in documentation.",
    }
    return f"```review\n{json.dumps(data, indent=2)}\n```"


def test_review_agent_scores(config):
    mock_llm = __import__("unittest").mock.MagicMock()
    mock_llm.generate.return_value = _make_review_response(85.0)
    mock_llm.model = "claude-test"

    agent = ReviewAgent(config, mock_llm)
    code_files = [CodeFile(path="module.py", content="def add(a, b): return a + b")]
    result = agent.execute(code_files)

    assert result.overall_score == 85.0
    assert len(result.dimensions) == 4
    assert result.passes_quality_gate is True  # 85 >= 70


def test_review_agent_fails_quality_gate(config):
    mock_llm = __import__("unittest").mock.MagicMock()
    mock_llm.generate.return_value = _make_review_response(45.0)
    mock_llm.model = "claude-test"

    agent = ReviewAgent(config, mock_llm)
    code_files = [CodeFile(path="module.py", content="def add(a, b): return a + b")]
    result = agent.execute(code_files)

    assert result.overall_score == 45.0
    assert result.passes_quality_gate is False


def test_review_agent_parse_malformed(config):
    mock_llm = __import__("unittest").mock.MagicMock()
    mock_llm.generate.return_value = "```review\nnot valid json\n```"
    mock_llm.model = "claude-test"

    agent = ReviewAgent(config, mock_llm)
    code_files = [CodeFile(path="module.py", content="def add(a, b): return a + b")]
    result = agent.execute(code_files)

    assert result.overall_score == 0.0
    assert result.passes_quality_gate is False


def test_review_agent_with_lint_output(config):
    mock_llm = __import__("unittest").mock.MagicMock()
    mock_llm.generate.return_value = _make_review_response(75.0)
    mock_llm.model = "claude-test"

    agent = ReviewAgent(config, mock_llm)
    code_files = [CodeFile(path="module.py", content="def add(a, b): return a + b")]
    result = agent.execute(code_files, lint_output="W291 trailing whitespace")
    assert result.overall_score == 75.0
