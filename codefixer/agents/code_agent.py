from __future__ import annotations

import re

from codefixer.agents.base import BaseAgent
from codefixer.config import Config
from codefixer.llm.client import AnthropicClient
from codefixer.llm.prompts import CODE_GENERATION_SYSTEM, CODE_GENERATION_WITH_FEEDBACK, build_code_gen_prompt
from codefixer.models import CodeFile, GenerationRequest, GenerationResult


class CodeGenerationAgent(BaseAgent):
    """Generates Python code from natural language requirements."""

    def __init__(self, config: Config, llm: AnthropicClient):
        super().__init__(config)
        self._llm = llm

    def execute(self, request: GenerationRequest) -> GenerationResult:
        system_prompt = CODE_GENERATION_SYSTEM
        if request.error_feedback or request.review_feedback:
            system_prompt = CODE_GENERATION_WITH_FEEDBACK + "\n\n" + system_prompt

        user_prompt = build_code_gen_prompt(request)

        response = self._llm.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )

        files = self._parse_code_blocks(response)
        if not files:
            files = [CodeFile(path="module.py", content=response.strip())]

        return GenerationResult(
            files=files,
            explanation=response if not files else None,
            iteration=getattr(request, "iteration", 0),
        )

    def _parse_code_blocks(self, text: str) -> list[CodeFile]:
        """Extract ```python ... ``` blocks. Supports named blocks via # filename: comment."""
        blocks: list[CodeFile] = []
        pattern = r"```(?:python)?\n(.*?)```"
        matches = re.findall(pattern, text, re.DOTALL)
        for i, match in enumerate(matches):
            content = match.strip()
            if not content:
                continue
            filename = "module.py" if i == 0 else f"module{i + 1}.py"
            # Check for # filename: comment on the first line
            lines = content.splitlines()
            if lines and re.match(r"#\s*filename:\s*(\S+)", lines[0]):
                filename = re.match(r"#\s*filename:\s*(\S+)", lines[0]).group(1)
                content = "\n".join(lines[1:]).strip()
            blocks.append(CodeFile(path=filename, content=content))
        return blocks
