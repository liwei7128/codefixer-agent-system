# CodeFixer - 多Agent闭环代码生成系统

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Anthropic](https://img.shields.io/badge/Anthropic-Claude_API-green.svg)](https://www.anthropic.com)

A multi-agent closed-loop system that generates, tests, debugs, and reviews Python code using the **Claude API**. Five specialized AI agents collaborate in a pipeline until the code passes all quality checks — no manual intervention required.

```mermaid
graph LR
    A[Requirements] --> B[Code Agent]
    B --> C[Test Agent]
    C --> D[Execution Agent]
    D -->|fail| E[Debug Agent]
    E --> B
    D -->|pass| F[Review Agent]
    F -->|quality >= 70| G[✓ Output]
    F -->|quality < 70| B
```

## Features

- **Full Pipeline**: requirements → code → tests → execution → debug → review → output
- **One-shot Commands**: generate, test, fix, or review individual files
- **Safe Sandbox**: code executes in isolated temp directories with timeout protection
- **Automatic Retry**: exponential backoff for API rate limits and server errors
- **Consecutive Error Detection**: identifies repeated failures and escalates attention
- **Quality Gate**: scores code across 4 dimensions (complexity, style, best practices, documentation)

## Quick Start

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (package manager)
- [Anthropic API key](https://console.anthropic.com/)

### Install

```bash
git clone https://github.com/liwei7128/codefixer-agent-system.git
cd codefixer-agent-system
uv sync
```

### Set API Key

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

### Usage

```bash
# Run full pipeline (generate → test → execute → debug → review)
uv run codefixer pipeline "Create a function that calculates fibonacci numbers"

# Run pipeline with requirements from file
uv run codefixer pipeline --file requirements.txt --max-iterations 3

# One-shot code generation
uv run codefixer generate "Write a calculator" -o ./output

# Generate tests for existing file and run them
uv run codefixer test my_code.py

# Debug and fix an existing file
uv run codefixer fix buggy_code.py

# Review code quality
uv run codefixer review my_code.py
```

### Run Tests

```bash
# All tests
uv run pytest tests/ -v

# Specific test suite
uv run pytest tests/test_pipeline.py -v
uv run pytest tests/test_sandbox.py -v
```

## Architecture

### Agents

| Agent | Type | Role |
|---|---|---|
| **CodeGenerationAgent** | LLM | Generates Python code from natural language requirements |
| **TestGenerationAgent** | LLM | Creates pytest unit tests (parametrized, edge cases, fuzz) |
| **ExecutionAgent** | Deterministic | Runs code in isolated sandbox, no token cost |
| **DebugAgent** | LLM + Thinking | Chain-of-thought error analysis and fix suggestions |
| **ReviewAgent** | LLM | Scores code 0-100 across 4 quality dimensions |

### Pipeline Flow

Each iteration:
1. **Code Agent** generates code from requirements (including error/review feedback from previous attempts)
2. **Test Agent** creates pytest test files
3. **Execution Agent** runs tests in a sandboxed subprocess
4. **On failure**: Debug Agent analyzes errors → feeds back to Code Agent → next iteration
5. **On success**: Review Agent scores code → if ≥ 70/100, pipeline passes

The pipeline terminates when tests pass AND quality score ≥ threshold, or when max iterations are reached.

### Project Structure

```
codefixer/
├── agents/           # Agent implementations
│   ├── code_agent.py      # Code generation
│   ├── test_agent.py      # Test generation
│   ├── execution_agent.py # Sandbox execution (no LLM)
│   ├── debug_agent.py     # Error analysis with thinking
│   └── review_agent.py    # Quality review
├── cli/
│   └── main.py       # CLI entry point (6 subcommands)
├── execution/
│   └── sandbox.py    # Subprocess isolation with temp dirs
├── llm/
│   ├── client.py     # AnthropicClient wrapper + retry logic
│   └── prompts.py    # System prompts for each agent
├── pipeline/
│   └── orchestrator.py # Main loop controller
├── models.py         # Data types (8 dataclasses + PipelineState)
└── config.py         # Config: env vars / TOML file
```

## Configuration

The system reads configuration from environment variables (prefix `CODEFAIL_`) or a TOML file:

```toml
[anthropic]
api_key = "${ANTHROPIC_API_KEY}"
model = "claude-sonnet-4-20250514"
max_tokens = 4096
temperature = 0.7

[pipeline]
max_iterations = 5
quality_gate_threshold = 70.0

[execution]
timeout_seconds = 30
working_directory = "./.codefixer_workspace"
```

Generate a default config file:
```bash
uv run codefixer init
```

## Tech Stack

- **Python 3.11+** with type annotations
- **[Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python)** — Claude API (standard + extended thinking)
- **[pytest](https://docs.pytest.org/)** — test generation target and test runner
- **[uv](https://docs.astral.sh/uv/)** — dependency management
