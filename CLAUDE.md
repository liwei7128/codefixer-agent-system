# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# install dependencies
uv add anthropic pytest
uv sync

# run all tests (49 tests across 10 test suites)
uv run pytest tests/ -v

# run a single test file
uv run pytest tests/test_sandbox.py -v

# run a single test
uv run pytest tests/test_models.py::test_pipeline_state_should_continue -v

# run pipeline (requires ANTHROPIC_API_KEY)
uv run codefixer pipeline "write a fibonacci function"

# run pipeline from file
uv run codefixer pipeline --file requirements.txt --max-iterations 3

# one-shot code generation
uv run codefixer generate "write a calculator" -o ./output

# generate & run tests for existing file
uv run codefixer test my_code.py

# debug & fix existing file
uv run codefixer fix buggy_code.py

# review code quality
uv run codefixer review my_code.py
```

## Architecture

Multi-agent closed-loop system: **Code Agent → Test Agent → Execution Agent → Debug/Review Agent → loop**.

### Data Flow

```
GenerationRequest → CodeGenerationAgent → GenerationResult
    → TestGenerationAgent → TestResult
        → ExecutionAgent → ExecutionResult
            → [fail] DebugAgent → ErrorDiagnosis (fed back to Code Agent)
            → [pass] ReviewAgent → ReviewResult (quality gate)
```

### Key Modules

| Module | Role |
|---|---|
| `pipeline/orchestrator.py` | Main loop controller. Calls 5 agents in sequence, tracks `PipelineState` across iterations. Entry: `run(requirements, max_iterations?)` |
| `models.py` | 8 dataclasses + `PipelineState`. All inter-agent data passes through these types. |
| `llm/client.py` | `AnthropicClient` wrapper. `generate()` for standard calls, `generate_with_thinking()` for chain-of-thought debugging. Retry with exponential backoff. |
| `llm/prompts.py` | System prompt templates + builder functions. Each agent has a dedicated prompt pair (prompt + builder). |
| `execution/sandbox.py` | `CodeSandbox` — subprocess isolation via temp dirs, `PYTHONPATH=""`, timeout, pre-compile syntax check. `execute_code()` for single files, `execute_pytest()` for test execution. Returns `SandboxResult`. |
| `agents/base.py` | `BaseAgent(ABC)` — all agents inherit from this. Single abstract method: `execute(*args, **kwargs)`. |
| `agents/code_agent.py` | Parses ```python blocks from LLM output. Supports `# filename:` convention for multi-file output. |
| `agents/test_agent.py` | Has `__test__ = False` to prevent pytest class collection. Generates pytest files for provided code. |
| `agents/execution_agent.py` | **Deterministic (no LLM)** — wraps `CodeSandbox`, translates `SandboxResult` → `ExecutionResult`. |
| `agents/debug_agent.py` | Uses `generate_with_thinking()` for chain-of-thought reasoning. Parses structured ```` ```diagnosis ```` blocks and extracts fix code from ```` ```python ```` blocks. |
| `agents/review_agent.py` | Scores code 0-100 across 4 dimensions (complexity, style, best_practices, documentation). Parses ```` ```review ```` JSON blocks. |
| `config.py` | `Config` frozen dataclass. Loaded from `CODEFAIL_*` env vars or TOML file. Validated on construction. |
| `cli/main.py` | 6 subcommands: `pipeline`, `generate`, `test`, `fix`, `review`, `init`. Argparse-based. Entry point for `codefixer` CLI. |

### Pipeline Loop

Each iteration: generate code → generate tests → execute tests → if fail: debug & feed error back → if pass: review & check quality gate (threshold: 70/100 from `Config.quality_gate_threshold`). Continues until tests pass AND quality >= threshold, or max_iterations reached.

**Error escalation**: `PipelineState.has_consecutive_identical_errors` detects when the same stderr appears in two successive iterations. When true, the orchestrator appends an escalation warning to the LLM prompt to force attention.

### State & Data Model

`PipelineState` tracks: requirements, max_iterations, current iteration, list of `IterationRecord`s, status string, final_output_dir. Key properties: `latest_record`, `error_summary` (concatenates stderr/stdout/diagnosis across all records), `has_consecutive_identical_errors`, `should_continue()`.

`IterationRecord` bundles one full cycle: code_attempt, tests, execution result, optional diagnosis, optional review.

Two parallel result classes exist:
- `SandboxResult` (in `sandbox.py`) — raw subprocess output
- `ExecutionResult` (in `models.py`) — pipeline-facing result from `ExecutionAgent`

### Testing

Tests use `pytest-mock` to mock `AnthropicClient` (no real API calls). The `mock_llm` fixture in `tests/conftest.py` provides a default mock with canned responses. Sandbox tests run real subprocesses and are the only tests with side effects (temp dirs). Pipeline tests wire all agents together with custom mock LLMs to verify loop behavior (pass, max iterations, debug loop recovery).

Test classes must set `__test__ = False` if their name ends in `Agent` to prevent pytest auto-collection.

### Config System

`Config` is a frozen dataclass. Priority: explicit `Config()` constructor > TOML file > `CODEFAIL_*` env vars > defaults. Key env vars: `ANTHROPIC_API_KEY`, `CODEFAIL_MODEL`, `CODEFAIL_MAX_ITERATIONS`, `CODEFAIL_TIMEOUT`, `CODEFAIL_QUALITY_GATE`. The default model is `claude-sonnet-4-20250514`.

### Working Directory

`Config.working_directory` (default `./.codefixer_workspace`) stores:
- Sandbox temp dirs (cleaned up per execution unless `cleanup_temp_files=False`)
- Per-iteration JSON logs at `logs/iter_{N:02d}.json` (code, tests, execution, diagnosis/review)
- Final output at `output_iter{N}/` when pipeline passes

### Key Design Decisions

- **Execution agent is deterministic** (no LLM) — zero token cost, can retry freely.
- **Safety**: generated code runs in temp dirs with `PYTHONPATH=""` and timeout. Temp dirs cleaned up in `finally` blocks.
- **Config override**: pass `max_iterations` to `PipelineOrchestrator.run()` rather than mutating the frozen `Config`.
- **File naming**: default first file is `module.py`, subsequent files numbered `module2.py`, etc. Tests default to `test_module.py`, `test_module2.py`.
- **`# filename:` convention**: put `# filename: relative/path.py` on the first line of a code block to control output path for multi-file generation.
- **AnthropicClient retry**: exponential backoff (5s, 10s, 20s) for rate limits, server errors (5xx), and connection errors. Non-5xx API status errors (`RateLimitError` excluded) are re-raised immediately.
