from __future__ import annotations

import re

from codefixer.agents.base import BaseAgent
from codefixer.config import Config
from codefixer.llm.client import AnthropicClient
from codefixer.llm.prompts import TEST_GENERATION_SYSTEM, build_test_gen_prompt
from codefixer.models import CodeFile, GenerationResult, TestResult


class TestGenerationAgent(BaseAgent):
    """Generates pytest unit tests for provided code."""
    __test__ = False  # Prevent pytest from collecting this as a test class

    def __init__(self, config: Config, llm: AnthropicClient):
        super().__init__(config)
        self._llm = llm

    def execute(self, code_result: GenerationResult, previous_errors: str = "") -> TestResult:
        user_prompt = build_test_gen_prompt(code_result.files, previous_errors)

        response = self._llm.generate(
            system_prompt=TEST_GENERATION_SYSTEM,
            user_prompt=user_prompt,
        )

        test_files = self._parse_code_blocks(response)
        if not test_files:
            test_files = [CodeFile(path="test_module.py", content=response.strip())]

        return TestResult(
            test_files=test_files,
            passed=False,
            output=response,
        )

    def _parse_code_blocks(self, text: str) -> list[CodeFile]:
        blocks: list[CodeFile] = []
        pattern = r"```(?:python)?\n(.*?)```"
        matches = re.findall(pattern, text, re.DOTALL)
        for i, match in enumerate(matches):
            content = match.strip()
            if not content:
                continue
            filename = f"test_module{i + 1}.py"
            lines = content.splitlines()
            if lines and re.match(r"#\s*filename:\s*(\S+)", lines[0]):
                filename = re.match(r"#\s*filename:\s*(\S+)", lines[0]).group(1)
                content = "\n".join(lines[1:]).strip()
            blocks.append(CodeFile(path=filename, content=content))
        return blocks
