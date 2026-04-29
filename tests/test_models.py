from __future__ import annotations

from codefixer.models import CodeFile, ExecutionResult, IterationRecord, PipelineState


def test_code_file():
    cf = CodeFile(path="test.py", content="print(1)")
    assert cf.path == "test.py"
    assert cf.content == "print(1)"


def test_execution_result_success():
    r = ExecutionResult(stdout="ok", stderr="", return_code=0)
    assert r.success is True


def test_execution_result_failure():
    r = ExecutionResult(stdout="", stderr="error", return_code=1)
    assert r.success is False


def test_execution_result_timed_out():
    r = ExecutionResult(stdout="", stderr="timeout", return_code=-1, timed_out=True)
    assert r.success is False


def test_pipeline_state_should_continue():
    s = PipelineState("test", max_iterations=3)
    assert s.status == "initialized"
    s.status = "running"
    assert s.should_continue() is True


def test_pipeline_state_max_iterations():
    s = PipelineState("test", max_iterations=2)
    s.status = "running"
    s.iteration = 2
    assert s.should_continue() is False


def test_pipeline_state_error_summary():
    s = PipelineState("test")
    s.status = "running"
    s.records.append(
        IterationRecord(
            number=1,
            code_attempt=None,  # type: ignore
            tests=None,  # type: ignore
            execution=ExecutionResult(
                stdout="hello", stderr="NameError: x", return_code=1
            ),
        )
    )
    summary = s.error_summary
    assert "Iteration 1" in summary
    assert "NameError: x" in summary


def test_pipeline_state_consecutive_identical_errors():
    s = PipelineState("test")
    s.status = "running"

    common_err = ExecutionResult(stdout="", stderr="Same error", return_code=1)
    s.records.append(IterationRecord(number=1, code_attempt=None, tests=None, execution=common_err))  # type: ignore
    assert s.has_consecutive_identical_errors is False

    s.records.append(IterationRecord(number=2, code_attempt=None, tests=None, execution=common_err))  # type: ignore
    assert s.has_consecutive_identical_errors is True


def test_pipeline_final_status_passed():
    s = PipelineState("test")
    s.status = "passed"
    s.iteration = 2
    s.final_output_dir = "/tmp/out"
    msg = s.final_status_message()
    assert "PASSED" in msg


def test_pipeline_final_status_max_iterations():
    s = PipelineState("test", max_iterations=5)
    s.status = "max_iterations_reached"
    s.iteration = 5
    msg = s.final_status_message()
    assert "max iterations" in msg
