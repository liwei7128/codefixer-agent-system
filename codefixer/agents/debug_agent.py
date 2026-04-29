from __future__ import annotations

import json
import re

from codefixer.agents.base import BaseAgent
from codefixer.config import Config
from codefixer.llm.client import AnthropicClient
from codefixer.llm.prompts import DEBUG_ANALYSIS_SYSTEM, build_debug_prompt
from codefixer.models import CodeFile, ErrorDiagnosis, ExecutionResult


class DebugAgent(BaseAgent):
    """Analyzes execution errors using chain-of-thought reasoning and suggests fixes."""

    def __init__(self, config: Config, llm: AnthropicClient):
        super().__init__(config)
        self._llm = llm

    def execute(
        self,
        code_files: list[CodeFile],
        exec_result: ExecutionResult,
        history: str = "",
    ) -> ErrorDiagnosis:
        user_prompt = build_debug_prompt(code_files, exec_result, history)

        visible, _ = self._llm.generate_with_thinking(
            system_prompt=DEBUG_ANALYSIS_SYSTEM,
            user_prompt=user_prompt,
            thinking_budget=2048,
            max_tokens=4096,
        )

        diagnosis = self._parse_diagnosis(visible)
        if not diagnosis.description:
            diagnosis.description = "No structured diagnosis found in LLM output."
            diagnosis.error_type = "unknown"

        fix_code = self._extract_fix_code(visible)
        diagnosis.suggested_fix_code = fix_code

        return diagnosis

    def _parse_diagnosis(self, text: str) -> ErrorDiagnosis:
        diag = ErrorDiagnosis()
        # Try to extract ```diagnosis ... ``` block
        diag_match = re.search(
            r"```diagnosis\n(.*?)```", text, re.DOTALL
        )
        if diag_match:
            block = diag_match.group(1).strip()
            et = re.search(r"error_type:\s*(\S+)", block)
            if et:
                diag.error_type = et.group(1)
            desc = re.search(r"description:\s*(.+?)(?:\n\w+:|$)", block, re.DOTALL)
            if desc:
                diag.description = desc.group(1).strip()
            aff = re.search(r"affected_lines:\s*(.+)", block)
            if aff:
                pairs = re.findall(r"(\S+):(\d+)", aff.group(1))
                diag.affected_lines = [(p[0], int(p[1])) for p in pairs]
            conf = re.search(r"confidence:\s*([\d.]+)", block)
            if conf:
                try:
                    diag.confidence = float(conf.group(1))
                except ValueError:
                    pass
        return diag

    def _extract_fix_code(self, text: str) -> str | None:
        # Prefer the last ```python block after diagnosis
        blocks = re.findall(r"```python\n(.*?)```", text, re.DOTALL)
        if blocks:
            return blocks[-1].strip()
        return None
