from __future__ import annotations

from codefixer.agents.execution_agent import ExecutionAgent
from codefixer.models import CodeFile


def test_execute_code(config):
    agent = ExecutionAgent(config)
    code = CodeFile(path="script.py", content="print('hello world')")
    result = agent.execute(code)
    assert result.success
    assert "hello world" in result.stdout


def test_execute_code_with_failure(config):
    agent = ExecutionAgent(config)
    code = CodeFile(path="script.py", content="1/0")
    result = agent.execute(code)
    assert not result.success
    assert "ZeroDivisionError" in result.stderr


def test_execute_with_pytest(config):
    agent = ExecutionAgent(config)
    code = CodeFile(path="module.py", content="def add(a, b): return a + b")
    tests = [
        CodeFile(
            path="test_module.py",
            content="from module import add\n\ndef test_add():\n    assert add(1, 2) == 3",
        )
    ]
    result = agent.execute(code, tests)
    assert result.success


def test_execute_with_pytest_failure(config):
    agent = ExecutionAgent(config)
    code = CodeFile(path="module.py", content="def add(a, b): return a - b")
    tests = [
        CodeFile(
            path="test_module.py",
            content="from module import add\n\ndef test_add():\n    assert add(1, 2) == 3",
        )
    ]
    result = agent.execute(code, tests)
    assert not result.success
