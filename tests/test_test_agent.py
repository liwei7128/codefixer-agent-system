from __future__ import annotations

from codefixer.agents.test_agent import TestGenerationAgent
from codefixer.models import CodeFile, GenerationResult


def test_test_agent_generates_tests(config, mock_llm):
    agent = TestGenerationAgent(config, mock_llm)
    code_result = GenerationResult(
        files=[CodeFile(path="module.py", content="def add(a, b): return a + b")]
    )
    result = agent.execute(code_result)
    assert len(result.test_files) >= 1
    assert "test" in result.test_files[0].path


def test_test_agent_with_previous_errors(config, mock_llm):
    agent = TestGenerationAgent(config, mock_llm)
    code_result = GenerationResult(
        files=[CodeFile(path="module.py", content="def add(a, b): return a + b")]
    )
    result = agent.execute(code_result, previous_errors="Previous test failed: AssertionError")
    assert len(result.test_files) >= 1


def test_parse_code_blocks(config, mock_llm):
    agent = TestGenerationAgent(config, mock_llm)
    blocks = agent._parse_code_blocks(
        "```python\n# filename: test_app.py\ndef test_foo(): pass\n```"
    )
    assert len(blocks) == 1
    assert blocks[0].path == "test_app.py"
    assert "test_foo" in blocks[0].content
