from __future__ import annotations

import json
import re

from codefixer.agents.base import BaseAgent
from codefixer.config import Config
from codefixer.llm.client import AnthropicClient
from codefixer.llm.prompts import REVIEW_SYSTEM, build_review_prompt
from codefixer.models import CodeFile, ReviewDimension, ReviewResult


class ReviewAgent(BaseAgent):
    """Assesses code quality across multiple dimensions using LLM review."""

    def __init__(self, config: Config, llm: AnthropicClient):
        super().__init__(config)
        self._llm = llm

    def execute(
        self,
        code_files: list[CodeFile],
        lint_output: str | None = None,
    ) -> ReviewResult:
        user_prompt = build_review_prompt(code_files, lint_output)

        response = self._llm.generate(
            system_prompt=REVIEW_SYSTEM,
            user_prompt=user_prompt,
        )

        result = self._parse_review(response)

        # Validate quality gate
        threshold = self.config.quality_gate_threshold
        result.passes_quality_gate = result.overall_score >= threshold

        return result

    def _parse_review(self, text: str) -> ReviewResult:
        """Parse the ```review JSON ``` block from the LLM response."""
        result = ReviewResult()

        review_match = re.search(r"```review\n(.*?)```", text, re.DOTALL)
        if not review_match:
            result.summary = "Failed to parse review response."
            result.overall_score = 0.0
            result.passes_quality_gate = False
            return result

        json_str = review_match.group(1).strip()
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError:
            # Try to extract JSON more loosely
            brace_start = json_str.find("{")
            brace_end = json_str.rfind("}")
            if brace_start >= 0 and brace_end > brace_start:
                try:
                    data = json.loads(json_str[brace_start : brace_end + 1])
                except json.JSONDecodeError:
                    result.summary = "Review response contained invalid JSON."
                    return result
            else:
                result.summary = "Review response contained no JSON."
                return result

        result.overall_score = float(data.get("overall_score", 0))
        result.summary = data.get("summary", "")

        for dim_data in data.get("dimensions", []):
            dim = ReviewDimension(
                name=dim_data.get("name", "unknown"),
                score=float(dim_data.get("score", 0)),
                issues=dim_data.get("issues", []),
                suggestions=dim_data.get("suggestions", []),
            )
            result.dimensions.append(dim)

        return result
