from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal


@dataclass
class CodeFile:
    """A single source file generated or used by the system."""
    path: str
    content: str


@dataclass
class GenerationRequest:
    requirements: str
    language: str = "python"
    context: str | None = None
    error_feedback: str | None = None
    review_feedback: str | None = None


@dataclass
class GenerationResult:
    files: list[CodeFile]
    explanation: str | None = None
    iteration: int = 0


@dataclass
class TestResult:
    test_files: list[CodeFile]
    passed: bool = False
    output: str = ""
    error: str | None = None
    summary: str | None = None


@dataclass
class ExecutionResult:
    stdout: str
    stderr: str
    return_code: int
    timed_out: bool = False
    duration_ms: int = 0
    command: str = ""

    @property
    def success(self) -> bool:
        return self.return_code == 0 and not self.timed_out


@dataclass
class ErrorDiagnosis:
    error_type: Literal["syntax_error", "runtime_error", "test_failure", "logic_error", "unknown"] = "unknown"
    description: str = ""
    affected_lines: list[tuple[str, int]] = field(default_factory=list)
    suggested_fix_code: str | None = None
    confidence: float = 0.0


@dataclass
class ReviewDimension:
    name: str
    score: float
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


@dataclass
class ReviewResult:
    overall_score: float = 0.0
    dimensions: list[ReviewDimension] = field(default_factory=list)
    summary: str = ""
    passes_quality_gate: bool = True


@dataclass
class IterationRecord:
    number: int
    code_attempt: GenerationResult
    tests: TestResult
    execution: ExecutionResult
    diagnosis: ErrorDiagnosis | None = None
    review: ReviewResult | None = None
    timestamp: float = field(default_factory=time.time)


class PipelineState:
    """Tracks state across all iterations of a pipeline run."""

    def __init__(self, requirements: str, max_iterations: int = 5):
        self.requirements = requirements
        self.max_iterations = max_iterations
        self.iteration: int = 0
        self.records: list[IterationRecord] = []
        self.status: str = "initialized"  # initialized | running | passed | max_iterations_reached | failed
        self.final_output_dir: str | None = None

    @property
    def latest_record(self) -> IterationRecord | None:
        return self.records[-1] if self.records else None

    @property
    def error_summary(self) -> str:
        parts: list[str] = []
        for rec in self.records:
            parts.append(f"=== Iteration {rec.number} ===")
            if rec.execution.stderr:
                parts.append(f"Error: {rec.execution.stderr[:500]}")
            if rec.execution.stdout:
                parts.append(f"Output: {rec.execution.stdout[:300]}")
            if rec.diagnosis:
                parts.append(f"Diagnosis: {rec.diagnosis.description[:300]}")
            parts.append("")
        return "\n".join(parts)

    @property
    def has_consecutive_identical_errors(self) -> bool:
        if len(self.records) < 2:
            return False
        last = self.records[-1].execution.stderr.strip()
        prev = self.records[-2].execution.stderr.strip()
        return bool(last and prev and last == prev)

    def should_continue(self) -> bool:
        return (
            self.status == "running"
            and self.iteration < self.max_iterations
        )

    def final_status_message(self) -> str:
        if self.status == "passed":
            return (
                f"Pipeline PASSED after {self.iteration} iteration(s). "
                f"Code is in {self.final_output_dir or 'working directory'}."
            )
        elif self.status == "max_iterations_reached":
            return (
                f"Pipeline reached max iterations ({self.max_iterations}) "
                f"without passing all checks. Best attempt: iteration "
                f"{self._best_iteration()}."
            )
        elif self.status == "failed":
            return f"Pipeline FAILED with an unrecoverable error."
        return f"Pipeline finished with status: {self.status}"

    def _best_iteration(self) -> int | None:
        best: int | None = None
        best_code = -1
        for i, rec in enumerate(self.records):
            rc = rec.execution.return_code
            if rc > best_code:
                best_code = rc
                best = i + 1
        return best
