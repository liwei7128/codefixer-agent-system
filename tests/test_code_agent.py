from __future__ import annotations

from codefixer.agents.code_agent import CodeGenerationAgent
from codefixer.models import GenerationRequest


def test_code_agent_generates_code(config, mock_llm):
    agent = CodeGenerationAgent(config, mock_llm)
    req = GenerationRequest(requirements="Write a function to add two numbers")
    result = agent.execute(req)
    assert len(result.files) >= 1
    assert "hello" in result.files[0].content or "world" in result.files[0].content


def test_code_agent_passes_error_feedback(config, mock_llm):
    agent = CodeGenerationAgent(config, mock_llm)
    req = GenerationRequest(
        requirements="Write a calculator",
        error_feedback="NameError: add is not defined",
        context="def foo(): pass",
    )
    result = agent.execute(req)
    assert len(result.files) >= 1


def test_code_agent_passes_review_feedback(config, mock_llm):
    agent = CodeGenerationAgent(config, mock_llm)
    req = GenerationRequest(
        requirements="Write a calculator",
        review_feedback="Score: 50/100. Missing docstrings.",
        context="def add(a, b): return a + b",
    )
    result = agent.execute(req)
    assert len(result.files) >= 1


def test_code_agent_empty_response(config):
    mock_llm_empty = __import__("unittest").mock.MagicMock()
    mock_llm_empty.generate.return_value = ""
    agent = CodeGenerationAgent(config, mock_llm_empty)
    req = GenerationRequest(requirements="Do something")
    result = agent.execute(req)
    assert len(result.files) == 1  # fallback: whole response as file


def test_parse_code_blocks_with_filenames(config, mock_llm):
    agent = CodeGenerationAgent(config, mock_llm)
    blocks = agent._parse_code_blocks(
        "```python\n# filename: app/main.py\nprint('hello')\n```"
    )
    assert len(blocks) == 1
    assert blocks[0].path == "app/main.py"
    assert "print" in blocks[0].content
