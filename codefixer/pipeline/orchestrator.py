from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from codefixer.agents.code_agent import CodeGenerationAgent
from codefixer.agents.debug_agent import DebugAgent
from codefixer.agents.execution_agent import ExecutionAgent
from codefixer.agents.review_agent import ReviewAgent
from codefixer.agents.test_agent import TestGenerationAgent
from codefixer.config import Config
from codefixer.llm.client import AnthropicClient
from codefixer.models import (
    CodeFile,
    ErrorDiagnosis,
    ExecutionResult,
    GenerationRequest,
    GenerationResult,
    IterationRecord,
    PipelineState,
    ReviewResult,
    TestResult,
)

logger = logging.getLogger(__name__)


class PipelineOrchestrator:
    """Orchestrates the multi-agent code generation pipeline."""

    def __init__(self, config: Config):
        self.config = config
        self._llm = AnthropicClient(config)
        self._code_agent = CodeGenerationAgent(config, self._llm)
        self._test_agent = TestGenerationAgent(config, self._llm)
        self._execution_agent = ExecutionAgent(config)
        self._debug_agent = DebugAgent(config, self._llm)
        self._review_agent = ReviewAgent(config, self._llm)

    def run(self, requirements: str, max_iterations: int | None = None) -> PipelineState:
        state = PipelineState(
            requirements=requirements,
            max_iterations=max_iterations or self.config.max_iterations,
        )
        state.status = "running"

        logger.info("Starting pipeline: %s", requirements[:80])

        while state.should_continue():
            state.iteration += 1
            logger.info("--- Iteration %d/%d ---", state.iteration, state.max_iterations)

            try:
                record = self._execute_iteration(state)
                state.records.append(record)
                self._log_iteration(state, record)

                if self._check_termination(state, record):
                    break

            except Exception as e:
                logger.exception("Unrecoverable error in iteration %d: %s", state.iteration, e)
                state.status = "failed"
                break

        if state.status == "running":
            state.status = "max_iterations_reached"

        logger.info("Pipeline finished: %s", state.status)
        return state

    def _execute_iteration(self, state: PipelineState) -> IterationRecord:
        iteration = state.iteration
        prev_record = state.latest_record

        # --- Step 1: Generate Code ---
        req = GenerationRequest(
            requirements=state.requirements,
            language="python",
        )

        if prev_record:
            req.context = self._format_previous_code(prev_record.code_attempt)
            if prev_record.diagnosis and prev_record.execution.stderr:
                req.error_feedback = (
                    f"Previous error: {prev_record.execution.stderr[:1000]}\n"
                    f"Diagnosis: {prev_record.diagnosis.description[:500]}"
                )
            elif prev_record.review and not prev_record.review.passes_quality_gate:
                req.review_feedback = (
                    f"Code review score: {prev_record.review.overall_score}/100\n"
                    f"Issues: {prev_record.review.summary[:500]}"
                )

        req.iteration = iteration
        code_result = self._code_agent.execute(req)
        logger.info("Code generated: %d file(s)", len(code_result.files))

        # --- Step 2: Generate Tests ---
        errors_for_tests = state.error_summary if state.records else ""
        test_result = self._test_agent.execute(code_result, errors_for_tests)
        logger.info("Tests generated: %d file(s)", len(test_result.test_files))

        # --- Step 3: Execute ---
        execution_result = self._execution_agent.execute(
            code=code_result.files,
            tests=test_result.test_files,
        )
        logger.info(
            "Execution: return_code=%d, duration=%dms",
            execution_result.return_code,
            execution_result.duration_ms,
        )

        record = IterationRecord(
            number=iteration,
            code_attempt=code_result,
            tests=test_result,
            execution=execution_result,
        )

        # --- Step 4: Debug or Review ---
        if not execution_result.success:
            record.diagnosis = self._debug_agent.execute(
                code_files=code_result.files,
                exec_result=execution_result,
                history=state.error_summary,
            )
            logger.info("Diagnosis: %s", record.diagnosis.error_type)
        else:
            record.review = self._review_agent.execute(
                code_files=code_result.files,
            )
            logger.info("Review score: %.1f", record.review.overall_score)

        return record

    def _check_termination(self, state: PipelineState, record: IterationRecord) -> bool:
        """Check if pipeline should terminate after this iteration."""
        if record.execution.success and record.review and record.review.passes_quality_gate:
            state.status = "passed"
            state.final_output_dir = self._save_final_code(record.code_attempt)
            return True
        return False

    def _format_previous_code(self, result: GenerationResult) -> str:
        parts: list[str] = []
        for f in result.files:
            parts.append(f"# {f.path}")
            parts.append(f.content)
        return "\n\n".join(parts)

    def _save_final_code(self, result: GenerationResult) -> str:
        output_dir = self.config.working_directory / f"output_iter{result.iteration}"
        output_dir.mkdir(parents=True, exist_ok=True)
        for cf in result.files:
            path = output_dir / cf.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(cf.content, encoding="utf-8")
        logger.info("Final code saved to %s", output_dir)
        return str(output_dir)

    def _log_iteration(self, state: PipelineState, record: IterationRecord) -> None:
        log_dir = self.config.working_directory / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"iter_{record.number:02d}.json"

        data = {
            "iteration": record.number,
            "timestamp": record.timestamp,
            "status": state.status,
            "code_files": [{"path": f.path, "content": f.content} for f in record.code_attempt.files],
            "test_files": [{"path": f.path, "content": f.content} for f in record.tests.test_files],
            "execution": {
                "return_code": record.execution.return_code,
                "stdout": record.execution.stdout,
                "stderr": record.execution.stderr,
                "timed_out": record.execution.timed_out,
                "duration_ms": record.execution.duration_ms,
            },
            "diagnosis": {
                "error_type": record.diagnosis.error_type,
                "description": record.diagnosis.description,
            } if record.diagnosis else None,
            "review": {
                "overall_score": record.review.overall_score,
                "passes_gate": record.review.passes_quality_gate,
                "summary": record.review.summary,
            } if record.review else None,
        }

        try:
            log_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:
            logger.warning("Failed to write log file %s", log_file)
