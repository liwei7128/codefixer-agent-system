from codefixer.models import GenerationRequest


CODE_GENERATION_SYSTEM = (
    "You are an expert Python programmer in an automated code generation system. "
    "Produce clean, correct, type-annotated Python 3.11 code based on the requirements.\n\n"
    "Rules:\n"
    "- Include complete type hints for all function signatures.\n"
    "- Use standard library only; no external dependencies.\n"
    "- Include a `if __name__ == '__main__':` demo block.\n"
    "- If requirements are ambiguous, make a reasonable default and note your assumption.\n"
    "- Output the code inside a single markdown python code block: ```python ... ```\n"
    "- If multiple files are needed, use multiple ```python blocks with a "
    "`# filename: relative/path.py` comment at the top of each block."
)

CODE_GENERATION_WITH_FEEDBACK = (
    "You are refining code based on test failures and debug analysis.\n"
    "Below is the previous version of the code, the errors encountered, and "
    "the debug analysis.\n"
    "Fix ALL issues before producing the next version.\n"
    "Make sure every function is fully defined (no placeholders).\n"
)

TEST_GENERATION_SYSTEM = (
    "You are an expert at writing pytest tests for automated code vetting.\n\n"
    "Rules:\n"
    "- Generate tests using pytest style (functions, not classes).\n"
    "- Cover ALL public functions in the provided code.\n"
    "- Include boundary conditions, edge cases, and randomized tests.\n"
    "- Each test must be independent.\n"
    "- Output ONLY the test code inside a single ```python block.\n"
    "- Import the module as: `from module import <functions>` or `import module`.\n"
    "- Include at least 5 test functions.\n"
    "- Include at least one test using `pytest.mark.parametrize`.\n"
    "- Include a test using random/fuzz inputs with the `random` module.\n"
)

DEBUG_ANALYSIS_SYSTEM = (
    "You are a senior debug engineer. Your task is to analyze code execution "
    "results and determine the root cause of failures.\n\n"
    "You MUST use step-by-step reasoning:\n"
    "1. Examine the code that was executed.\n"
    "2. Examine the error output and stack trace.\n"
    "3. Identify the root cause of each error.\n"
    "4. Determine which lines are affected.\n"
    "5. Propose a specific fix.\n\n"
    "Output in this format:\n"
    "```diagnosis\n"
    "error_type: <syntax_error|runtime_error|test_failure|logic_error>\n"
    "description: <clear explanation of what went wrong>\n"
    "affected_lines: <file:line_number, ...>\n"
    "confidence: <0.0-1.0>\n"
    "```\n"
    "```python\n"
    "<fixed code — complete file, not just diff>\n"
    "```"
)

REVIEW_SYSTEM = (
    "You are a code quality reviewer. Assess the provided Python code across "
    "four dimensions. Score each dimension 0-100.\n\n"
    "Dimensions:\n"
    "1. complexity — Is the code overly complex? Are functions too long? "
    "Is there unnecessary nesting?\n"
    "2. style — Does the code follow PEP 8? Are names descriptive? "
    "Is the formatting consistent?\n"
    "3. best_practices — Does it use appropriate data structures? "
    "Is error handling adequate? Are type hints used?\n"
    "4. documentation — Are there docstrings? Are comments helpful?\n\n"
    "Output a JSON-like block:\n"
    "```review\n"
    "{\n"
    "  \"overall_score\": 85,\n"
    "  \"dimensions\": [\n"
    "    {\"name\": \"complexity\", \"score\": 80, \"issues\": [...], \"suggestions\": [...]},\n"
    "    ...\n"
    "  ],\n"
    "  \"summary\": \"Overall assessment...\"\n"
    "}\n"
    "```"
)


# Builder functions

def build_code_gen_prompt(request: GenerationRequest) -> str:
    if request.error_feedback:
        parts = [
            "## Previous Code\n```python",
            request.context or "",
            "```\n",
            "## Errors / Feedback",
            request.error_feedback,
            "",
            "Please produce a corrected version of the code.",
        ]
        return "\n".join(parts)

    if request.review_feedback:
        parts = [
            "## Previous Code\n```python",
            request.context or "",
            "```\n",
            "## Code Review Feedback",
            request.review_feedback,
            "",
            "Improve the code based on the review feedback while keeping the same functionality.",
        ]
        return "\n".join(parts)

    parts = [
        "## Requirements",
        request.requirements,
        "",
        "Generate Python 3.11 code that satisfies these requirements.",
    ]
    return "\n".join(parts)


def build_test_gen_prompt(code_files: list, previous_errors: str = "") -> str:
    parts = ["Generate pytest unit tests for the following code.\n"]
    for cf in code_files:
        parts.append(f"### {cf.path}")
        parts.append(f"```python\n{cf.content}\n```\n")

    if previous_errors:
        parts.append("## Previous test run output (for context):")
        parts.append(previous_errors)
        parts.append("")

    return "\n".join(parts)


def build_debug_prompt(code_files: list, exec_result, history: str = "") -> str:
    parts = ["## Source Code\n"]
    for cf in code_files:
        parts.append(f"### {cf.path}")
        parts.append(f"```python\n{cf.content}\n```\n")

    parts.append("## Execution Result")
    parts.append(f"Return code: {exec_result.return_code}")
    if exec_result.timed_out:
        parts.append("Timed out: Yes")
    parts.append(f"STDOUT:\n{exec_result.stdout}")
    parts.append(f"STDERR:\n{exec_result.stderr}")

    if history:
        parts.append("\n## Previous Iteration History")
        parts.append(history)

    return "\n".join(parts)


def build_review_prompt(code_files: list, lint_output: str | None = None) -> str:
    parts = ["Review the following Python code.\n"]
    for cf in code_files:
        parts.append(f"### {cf.path}")
        parts.append(f"```python\n{cf.content}\n```\n")

    if lint_output:
        parts.append("## Linter Output")
        parts.append(lint_output)
        parts.append("")

    return "\n".join(parts)
