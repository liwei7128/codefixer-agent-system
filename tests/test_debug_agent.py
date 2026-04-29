from __future__ import annotations

from codefixer.agents.debug_agent import DebugAgent
from codefixer.models import CodeFile, ExecutionResult


def test_debug_agent_diagnoses(config, mock_llm):
    agent = DebugAgent(config, mock_llm)
    code_files = [CodeFile(path="module.py", content="def hello():\n    return x")]
    exec_result = ExecutionResult(
        stdout="", stderr="NameError: name 'x' is not defined", return_code=1
    )
    diagnosis = agent.execute(code_files, exec_result)
    assert diagnosis.error_type == "runtime_error"
    assert "NameError" in diagnosis.description or "x" in diagnosis.description


def test_debug_agent_suggests_fix(config, mock_llm):
    agent = DebugAgent(config, mock_llm)
    code_files = [CodeFile(path="module.py", content="def hello():\n    return x")]
    exec_result = ExecutionResult(
        stdout="", stderr="NameError: name 'x' is not defined", return_code=1
    )
    diagnosis = agent.execute(code_files, exec_result)
    assert diagnosis.suggested_fix_code is not None
    assert "def hello" in diagnosis.suggested_fix_code


def test_debug_agent_with_history(config, mock_llm):
    agent = DebugAgent(config, mock_llm)
    code_files = [CodeFile(path="module.py", content="def add(a, b): return a - b")]
    exec_result = ExecutionResult(
        stdout="", stderr="AssertionError: assert (1 - 2) == 3", return_code=1
    )
    diagnosis = agent.execute(code_files, exec_result, history="=== Iteration 1 ===\nError: ...")
    assert diagnosis.error_type is not None


def test_parse_diagnosis(config, mock_llm):
    agent = DebugAgent(config, mock_llm)
    text = """```diagnosis
error_type: syntax_error
description: Missing colon in function definition
affected_lines: module.py:5
confidence: 0.95
```"""
    d = agent._parse_diagnosis(text)
    assert d.error_type == "syntax_error"
    assert d.confidence == 0.95
    assert ("module.py", 5) in d.affected_lines


def test_extract_fix_code(config, mock_llm):
    agent = DebugAgent(config, mock_llm)
    text = "some text\n```python\ndef fixed():\n    return 42\n```"
    code = agent._extract_fix_code(text)
    assert code is not None
    assert "def fixed" in code
