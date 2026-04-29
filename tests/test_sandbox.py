from __future__ import annotations

from pathlib import Path

import pytest

from codefixer.execution.sandbox import CodeSandbox, SandboxError
from codefixer.models import CodeFile


@pytest.fixture
def sandbox(tmp_path: Path) -> CodeSandbox:
    return CodeSandbox(working_dir=tmp_path, timeout=10, cleanup=True)


def test_execute_valid_code(sandbox: CodeSandbox):
    result = sandbox.execute_code("print('hello')", "hello.py")
    assert result.return_code == 0
    assert "hello" in result.stdout
    assert not result.timed_out


def test_execute_syntax_error(sandbox: CodeSandbox):
    result = sandbox.execute_code("def foo( :", "bad.py")
    assert result.return_code == -2
    assert "SyntaxError" in result.stderr


def test_execute_runtime_error(sandbox: CodeSandbox):
    result = sandbox.execute_code("1/0", "error.py")
    assert result.return_code == 1
    assert "ZeroDivisionError" in result.stderr


def test_execute_timeout(sandbox: CodeSandbox):
    code = "import time\nwhile True: time.sleep(1)"
    result = sandbox.execute_code(code, "infinite.py")
    assert result.timed_out
    assert "timed out" in result.stderr.lower()


def test_execute_pytest_pass(sandbox: CodeSandbox):
    code = CodeFile(path="module.py", content="def add(a, b): return a + b")
    tests = [
        CodeFile(
            path="test_module.py",
            content="from module import add\n\ndef test_add():\n    assert add(1, 2) == 3",
        )
    ]
    result = sandbox.execute_pytest([code], tests)
    assert result.return_code == 0
    assert "passed" in result.stdout.lower() or "PASSED" in result.stdout


def test_execute_pytest_fail(sandbox: CodeSandbox):
    code = CodeFile(path="module.py", content="def add(a, b): return a - b")
    tests = [
        CodeFile(
            path="test_module.py",
            content="from module import add\n\ndef test_add():\n    assert add(1, 2) == 3",
        )
    ]
    result = sandbox.execute_pytest([code], tests)
    assert result.return_code == 1
    assert "FAILED" in result.stdout


def test_sandbox_cleanup(tmp_path: Path):
    sandbox = CodeSandbox(working_dir=tmp_path, timeout=10, cleanup=True)
    sandbox.execute_code("print('hi')", "script.py")
    # Temp dirs should be cleaned up
    temp_dirs = list(tmp_path.glob("cfx_*"))
    assert len(temp_dirs) == 0


def test_sandbox_no_cleanup(tmp_path: Path):
    sandbox = CodeSandbox(working_dir=tmp_path, timeout=10, cleanup=False)
    sandbox.execute_code("print('hi')", "script.py")
    temp_dirs = list(tmp_path.glob("cfx_*"))
    assert len(temp_dirs) >= 1


def test_multi_file_execution(sandbox: CodeSandbox):
    code = [
        CodeFile(path="utils.py", content="def multiply(a, b): return a * b"),
        CodeFile(path="main.py", content="from utils import multiply\nprint(multiply(3, 4))"),
    ]
    tests = [
        CodeFile(
            path="test_utils.py",
            content="from utils import multiply\n\ndef test_multiply():\n    assert multiply(3, 4) == 12",
        )
    ]
    result = sandbox.execute_pytest(code, tests)
    assert result.return_code == 0
