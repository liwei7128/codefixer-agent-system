from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from codefixer.models import CodeFile

logger = logging.getLogger(__name__)


class SandboxError(Exception):
    """Raised when the sandbox itself fails (not the code under test)."""


class CodeSandbox:
    """Isolated subprocess execution environment for generated code."""

    def __init__(self, working_dir: Path, timeout: int = 30, cleanup: bool = True):
        self._base_dir = working_dir.resolve()
        self._timeout = timeout
        self._cleanup = cleanup
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def execute_code(self, code: str, filename: str = "script.py") -> "SandboxResult":
        """Write a single code string to a temp file and execute it."""
        temp_dir = self._create_temp_dir()
        try:
            filepath = temp_dir / filename
            filepath.write_text(code, encoding="utf-8")

            # Pre-compile syntax check
            try:
                compile(code, str(filepath), "exec")
            except SyntaxError as e:
                return SandboxResult(
                    stdout="",
                    stderr=f"SyntaxError: {e}",
                    return_code=-2,
                    duration_ms=0,
                )

            return self._run_subprocess(
                [sys.executable, str(filepath)],
                cwd=temp_dir,
                timeout=self._timeout,
            )
        finally:
            if self._cleanup:
                self._teardown(temp_dir)

    def execute_pytest(
        self,
        source_files: list[CodeFile],
        test_files: list[CodeFile],
        timeout: int | None = None,
    ) -> "SandboxResult":
        """Write source + test files to a temp dir and run pytest."""
        temp_dir = self._create_temp_dir()
        try:
            self._write_files(temp_dir, source_files + test_files)
            self._ensure_init_files(temp_dir)

            # Pre-check test syntax
            for tf in test_files:
                filepath = temp_dir / tf.path
                try:
                    compile(tf.content, str(filepath), "exec")
                except SyntaxError as e:
                    return SandboxResult(
                        stdout="",
                        stderr=f"SyntaxError in {tf.path}: {e}",
                        return_code=-2,
                        duration_ms=0,
                    )

            # Check pytest availability
            try:
                subprocess.run(
                    [sys.executable, "-m", "pytest", "--version"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    env={**os.environ, "PYTHONPATH": ""},
                )
            except (FileNotFoundError, subprocess.TimeoutExpired):
                return SandboxResult(
                    stdout="",
                    stderr="pytest is required but not found. Run `uv add pytest`.",
                    return_code=-3,
                    duration_ms=0,
                )

            return self._run_subprocess(
                [sys.executable, "-m", "pytest", "-v", "--tb=short", str(temp_dir)],
                cwd=temp_dir,
                timeout=timeout or self._timeout,
                extra_env={"PYTHONPATH": str(temp_dir)},
            )
        finally:
            if self._cleanup:
                self._teardown(temp_dir)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _create_temp_dir(self, prefix: str = "cfx_") -> Path:
        try:
            return Path(tempfile.mkdtemp(dir=str(self._base_dir), prefix=prefix))
        except OSError as e:
            raise SandboxError(f"Failed to create temp directory: {e}") from e

    def _write_files(self, target_dir: Path, files: list[CodeFile]) -> None:
        for f in files:
            full_path = target_dir / f.path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(f.content, encoding="utf-8")

    @staticmethod
    def _ensure_init_files(temp_dir: Path) -> None:
        """Create __init__.py in subdirectories so multi-module imports work."""
        for dirpath, dirnames, _ in os.walk(str(temp_dir)):
            cur = Path(dirpath)
            if cur == temp_dir:
                continue
            init_file = cur / "__init__.py"
            if not init_file.exists():
                init_file.write_text("", encoding="utf-8")

    def _run_subprocess(
        self,
        cmd: list[str],
        cwd: Path,
        timeout: int,
        extra_env: dict[str, str] | None = None,
    ) -> "SandboxResult":
        start = time.perf_counter()
        env = {**os.environ, "PYTHONPATH": ""}
        if extra_env:
            env.update(extra_env)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(cwd),
                env=env,
            )
            elapsed = int((time.perf_counter() - start) * 1000)
            return SandboxResult(
                stdout=proc.stdout,
                stderr=proc.stderr,
                return_code=proc.returncode,
                duration_ms=elapsed,
                command=" ".join(cmd),
            )
        except subprocess.TimeoutExpired:
            elapsed = int((time.perf_counter() - start) * 1000)
            return SandboxResult(
                stdout="",
                stderr=f"Execution timed out after {timeout}s",
                return_code=-1,
                timed_out=True,
                duration_ms=elapsed,
                command=" ".join(cmd),
            )

    def _teardown(self, temp_dir: Path) -> None:
        def _onerror(func, path, exc_info):
            logger.warning("Failed to clean up %s: %s", path, exc_info[1])

        try:
            shutil.rmtree(str(temp_dir), onerror=_onerror)
        except Exception:
            pass


class SandboxResult:
    """Result from a sandboxed code execution."""

    def __init__(
        self,
        stdout: str = "",
        stderr: str = "",
        return_code: int = 0,
        timed_out: bool = False,
        duration_ms: int = 0,
        command: str = "",
    ):
        self.stdout = stdout
        self.stderr = stderr
        self.return_code = return_code
        self.timed_out = timed_out
        self.duration_ms = duration_ms
        self.command = command

    @property
    def success(self) -> bool:
        return self.return_code == 0 and not self.timed_out
