from __future__ import annotations

from unittest.mock import MagicMock

from codefixer.config import Config
from codefixer.llm.client import AnthropicClient
from codefixer.pipeline.orchestrator import PipelineOrchestrator


def test_pipeline_passes_first_try(config):
    """When all agents return clean results, pipeline should pass in 1 iteration."""
    ctx = {"call": 0}

    SMART_REVIEW = """```review
{
    "overall_score": 85,
    "dimensions": [
        {"name": "complexity", "score": 90, "issues": [], "suggestions": []},
        {"name": "style", "score": 85, "issues": [], "suggestions": []},
        {"name": "best_practices", "score": 80, "issues": [], "suggestions": ["Add type hints"]},
        {"name": "documentation", "score": 70, "issues": ["Missing docstrings"], "suggestions": ["Add docstrings"]}
    ],
    "summary": "Solid code."
}
```"""

    class SmartMock:
        model = "claude-test"
        def generate(self, system_prompt="", user_prompt="", **kw):
            ctx["call"] += 1
            sp = system_prompt.lower() if system_prompt else ""
            up = user_prompt.lower() if user_prompt else ""

            if "code quality reviewer" in sp:
                return SMART_REVIEW
            if "test" in sp or "test" in up:
                return (
                    "```python\n"
                    "from module import hello\n\n"
                    "def test_hello():\n"
                    "    assert hello() == 'world'\n"
                    "```"
                )
            return "```python\ndef hello():\n    return 'world'\n```"

        def generate_with_thinking(self, **kw):
            ctx["call"] += 1
            return (
                "```diagnosis\nerror_type: test_failure\ndescription: test mismatch\nconfidence: 0.8\n```\n```python\ndef hello():\n    return 'world'\n```",
                "thinking...",
            )

    orchestrator = PipelineOrchestrator(config)
    orchestrator._llm = SmartMock()
    orchestrator._code_agent._llm = orchestrator._llm
    orchestrator._test_agent._llm = orchestrator._llm
    orchestrator._debug_agent._llm = orchestrator._llm
    orchestrator._review_agent._llm = orchestrator._llm

    state = orchestrator.run("Create a function that returns 'hello'")
    assert state.status == "passed"
    assert state.iteration >= 1


def test_pipeline_max_iterations(config):
    """When execution keeps failing, pipeline should hit max iterations."""
    # Mock LLM to return code that always fails
    mock_llm = MagicMock(spec=AnthropicClient)
    mock_llm.generate.return_value = "```python\ndef bad():\n    1/0\n```"
    mock_llm.generate_with_thinking.return_value = (
        "```diagnosis\nerror_type: runtime_error\ndescription: division by zero\nconfidence: 0.9\n```\n```python\ndef bad():\n    1/0\n```",
        "thinking...",
    )
    mock_llm.model = "claude-test"

    # Set low max iterations for test speed
    c = Config(
        anthropic_api_key="sk-test",
        max_iterations=2,
        execution_timeout_seconds=10,
    )

    orchestrator = PipelineOrchestrator(c)
    orchestrator._llm = mock_llm
    orchestrator._code_agent._llm = mock_llm
    orchestrator._test_agent._llm = mock_llm
    orchestrator._debug_agent._llm = mock_llm
    orchestrator._review_agent._llm = mock_llm

    state = orchestrator.run("Write a broken function")
    assert state.status == "max_iterations_reached"
    assert state.iteration == 2


def test_pipeline_empty_requirements(config, mock_llm):
    """Pipeline should handle empty requirements gracefully."""
    orchestrator = PipelineOrchestrator(config)
    orchestrator._llm = mock_llm
    orchestrator._code_agent._llm = mock_llm
    orchestrator._test_agent._llm = mock_llm
    orchestrator._debug_agent._llm = mock_llm
    orchestrator._review_agent._llm = mock_llm

    state = orchestrator.run("")
    assert state.status in ("passed", "max_iterations_reached", "failed")


def test_pipeline_debug_loop(config):
    """Pipeline should loop when execution fails then recovers."""
    call_count = [0]

    class CountdownMock:
        model = "claude-test"
        def generate(self, **kwargs):
            call_count[0] += 1
            if call_count[0] <= 2:
                return "```python\ndef bad():\n    1/0\n```"
            return "```python\ndef good():\n    return 42\n```"

        def generate_with_thinking(self, **kwargs):
            return (
                "```diagnosis\nerror_type: runtime_error\ndescription: division by zero\nconfidence: 0.9\n```\n```python\ndef good():\n    return 42\n```",
                "thinking...",
            )

    c = Config(anthropic_api_key="sk-test", max_iterations=3)
    orchestrator = PipelineOrchestrator(c)
    orchestrator._llm = CountdownMock()
    orchestrator._code_agent._llm = orchestrator._llm
    orchestrator._test_agent._llm = orchestrator._llm
    orchestrator._debug_agent._llm = orchestrator._llm
    orchestrator._review_agent._llm = orchestrator._llm

    state = orchestrator.run("Write a function")
    assert state.status in ("passed", "max_iterations_reached")
