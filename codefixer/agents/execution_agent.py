from __future__ import annotations

from codefixer.agents.base import BaseAgent
from codefixer.config import Config
from codefixer.execution.sandbox import CodeSandbox
from codefixer.models import CodeFile, ExecutionResult


class ExecutionAgent(BaseAgent):
    """Runs code in a sandbox and captures results. Deterministic — no LLM calls."""

    def __init__(self, config: Config):
        super().__init__(config)
        self._sandbox = CodeSandbox(
            working_dir=config.working_directory,
            timeout=config.execution_timeout_seconds,
            cleanup=config.cleanup_temp_files,
        )

    def execute(
        self,
        code: CodeFile | list[CodeFile],
        tests: list[CodeFile] | None = None,
    ) -> ExecutionResult:
        if tests is not None:
            sources = code if isinstance(code, list) else [code]
            result = self._sandbox.execute_pytest(
                source_files=sources,
                test_files=tests,
                timeout=self.config.execution_timeout_seconds,
            )
        else:
            single = code if isinstance(code, CodeFile) else code[0]
            result = self._sandbox.execute_code(
                code=single.content,
                filename=single.path,
            )

        return ExecutionResult(
            stdout=result.stdout,
            stderr=result.stderr,
            return_code=result.return_code,
            timed_out=result.timed_out,
            duration_ms=result.duration_ms,
            command=result.command,
        )
