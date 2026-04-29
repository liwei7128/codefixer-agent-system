from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self


@dataclass(frozen=True)
class Config:
    # Anthropic / LLM
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"
    anthropic_max_tokens: int = 4096
    anthropic_temperature: float = 0.7

    # Pipeline limits
    max_iterations: int = 5
    quality_gate_threshold: float = 70.0

    # Execution sandbox
    execution_timeout_seconds: int = 30
    working_directory: Path = Path("./.codefixer_workspace")
    cleanup_temp_files: bool = True

    # Feature flags
    enable_ruff_linting: bool = False
    debug_mode: bool = False

    _env_prefix: str = "CODEFAIL"

    def validate(self) -> None:
        if not self.anthropic_api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY is not set. Provide it via environment variable, "
                "config file, or Config(anthropic_api_key=...)."
            )
        if self.max_iterations < 1:
            raise ValueError("max_iterations must be >= 1")
        if self.execution_timeout_seconds < 1:
            raise ValueError("execution_timeout_seconds must be >= 1")

    @classmethod
    def from_env(cls) -> Self:
        key = os.environ.get("ANTHROPIC_API_KEY", "")
        model = os.environ.get(f"{cls._env_prefix}_MODEL", "claude-sonnet-4-20250514")
        max_tok = int(os.environ.get(f"{cls._env_prefix}_MAX_TOKENS", "4096"))
        temp = float(os.environ.get(f"{cls._env_prefix}_TEMPERATURE", "0.7"))
        max_iter = int(os.environ.get(f"{cls._env_prefix}_MAX_ITERATIONS", "5"))
        quality = float(os.environ.get(f"{cls._env_prefix}_QUALITY_GATE", "70.0"))
        timeout = int(os.environ.get(f"{cls._env_prefix}_TIMEOUT", "30"))

        config = cls(
            anthropic_api_key=key,
            anthropic_model=model,
            anthropic_max_tokens=max_tok,
            anthropic_temperature=temp,
            max_iterations=max_iter,
            quality_gate_threshold=quality,
            execution_timeout_seconds=timeout,
        )
        config.validate()
        return config

    @classmethod
    def from_file(cls, path: Path) -> Self:
        with open(path, "rb") as f:
            data = tomllib.load(f)

        def resolve_var(value: str) -> str:
            m = re.match(r"\$\{(\w+)\}", value)
            if m:
                return os.environ.get(m.group(1), "")
            return value

        def safe_int(v: object, default: int) -> int:
            try:
                return int(v)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                return default

        def safe_float(v: object, default: float) -> float:
            try:
                return float(v)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                return default

        anthropic = data.get("anthropic", {})
        pipeline = data.get("pipeline", {})
        execution = data.get("execution", {})

        key = resolve_var(anthropic.get("api_key", ""))
        if not key:
            key = os.environ.get("ANTHROPIC_API_KEY", "")

        config = cls(
            anthropic_api_key=key,
            anthropic_model=anthropic.get("model", "claude-sonnet-4-20250514"),
            anthropic_max_tokens=safe_int(anthropic.get("max_tokens"), 4096),
            anthropic_temperature=safe_float(anthropic.get("temperature"), 0.7),
            max_iterations=safe_int(pipeline.get("max_iterations"), 5),
            quality_gate_threshold=safe_float(pipeline.get("quality_gate_threshold"), 70.0),
            execution_timeout_seconds=safe_int(execution.get("timeout_seconds"), 30),
            working_directory=Path(execution.get("working_directory", "./.codefixer_workspace")),
        )
        config.validate()
        return config

    @classmethod
    def from_env_with_fallback(cls, file_path: Path | None = None) -> Self:
        if file_path and file_path.exists():
            return cls.from_file(file_path)
        return cls.from_env()
