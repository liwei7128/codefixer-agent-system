from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from codefixer.config import Config
from codefixer.models import CodeFile
from codefixer.pipeline.orchestrator import PipelineOrchestrator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="codefixer",
        description="Multi-agent closed-loop system for code generation, testing, and debugging.",
    )
    parser.add_argument(
        "--config", "-c",
        type=Path,
        help="Path to TOML config file",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )

    sub = parser.add_subparsers(dest="command", help="Available commands")

    # pipeline
    p_pipeline = sub.add_parser("pipeline", help="Run full pipeline (code -> test -> exec -> fix -> review)")
    p_pipeline.add_argument("requirements", nargs="?", help="Requirements string")
    p_pipeline.add_argument("--file", "-f", type=Path, help="Read requirements from file")
    p_pipeline.add_argument("--output", "-o", type=Path, help="Output directory")
    p_pipeline.add_argument("--max-iterations", type=int, help="Override max iterations")

    # generate (one-shot)
    p_gen = sub.add_parser("generate", help="Generate code from requirements (no pipeline)")
    p_gen.add_argument("requirements", nargs="?", help="Requirements string")
    p_gen.add_argument("--file", "-f", type=Path, help="Read requirements from file")
    p_gen.add_argument("--output", "-o", type=Path, help="Output directory")

    # test
    p_test = sub.add_parser("test", help="Generate + run tests for existing file")
    p_test.add_argument("file", type=Path, help="Path to Python file")

    # fix
    p_fix = sub.add_parser("fix", help="Debug + fix existing file")
    p_fix.add_argument("file", type=Path, help="Path to Python file")

    # review
    p_review = sub.add_parser("review", help="Review existing file")
    p_review.add_argument("file", type=Path, help="Path to Python file")

    # init
    sub.add_parser("init", help="Generate default config file")

    args = parser.parse_args(argv)
    if args.verbose:
        logging.basicConfig(level=logging.DEBUG, format="%(levelname)s %(message)s")
    else:
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        config = Config.from_env_with_fallback(args.config)
    except ValueError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        return 1

    if args.command == "pipeline":
        return _cmd_pipeline(config, args)
    elif args.command == "generate":
        return _cmd_generate(config, args)
    elif args.command == "test":
        return _cmd_test(config, args)
    elif args.command == "fix":
        return _cmd_fix(config, args)
    elif args.command == "review":
        return _cmd_review(config, args)
    elif args.command == "init":
        return _cmd_init()
    else:
        parser.print_help()
        return 0


def _resolve_requirements(args) -> str:
    if args.file:
        return args.file.read_text(encoding="utf-8")
    if args.requirements:
        return args.requirements
    print("Error: requirements or --file required", file=sys.stderr)
    sys.exit(1)


def _cmd_pipeline(config: Config, args) -> int:
    requirements = _resolve_requirements(args)
    orchestrator = PipelineOrchestrator(config)
    state = orchestrator.run(requirements, max_iterations=args.max_iterations)
    print(f"\n{'='*60}")
    print(state.final_status_message())
    print(f"{'='*60}")

    for rec in state.records:
        status = "PASS" if rec.execution.success else "FAIL"
        review_score = f" | Review: {rec.review.overall_score:.0f}/100" if rec.review else ""
        diag_type = f" | {rec.diagnosis.error_type}" if rec.diagnosis else ""
        print(f"  Iter {rec.number}: {status}{review_score}{diag_type}")

    return 0 if state.status == "passed" else 1


def _cmd_generate(config: Config, args) -> int:
    from codefixer.llm.client import AnthropicClient
    from codefixer.agents.code_agent import CodeGenerationAgent
    from codefixer.models import GenerationRequest

    requirements = _resolve_requirements(args)
    llm = AnthropicClient(config)
    agent = CodeGenerationAgent(config, llm)
    req = GenerationRequest(requirements=requirements)
    result = agent.execute(req)

    output_dir = args.output or Path.cwd()
    output_dir.mkdir(parents=True, exist_ok=True)
    for cf in result.files:
        path = output_dir / cf.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(cf.content, encoding="utf-8")
        print(f"Wrote {path}")
    return 0


def _cmd_test(config: Config, args) -> int:
    from codefixer.llm.client import AnthropicClient
    from codefixer.agents.test_agent import TestGenerationAgent
    from codefixer.agents.execution_agent import ExecutionAgent
    from codefixer.models import GenerationResult

    code_content = args.file.read_text(encoding="utf-8")
    code_file = CodeFile(path=args.file.name, content=code_content)
    gen_result = GenerationResult(files=[code_file])

    llm = AnthropicClient(config)
    test_agent = TestGenerationAgent(config, llm)
    test_result = test_agent.execute(gen_result)

    print(f"Generated {len(test_result.test_files)} test file(s)")
    for tf in test_result.test_files:
        print(f"\n--- {tf.path} ---")
        print(tf.content[:500])

    exec_agent = ExecutionAgent(config)
    exec_result = exec_agent.execute(code=code_file, tests=test_result.test_files)

    print(f"\n--- Execution ---")
    print(f"Return code: {exec_result.return_code}")
    if exec_result.stdout:
        print(f"STDOUT:\n{exec_result.stdout[:1000]}")
    if exec_result.stderr:
        print(f"STDERR:\n{exec_result.stderr[:1000]}")

    return 0 if exec_result.success else 1


def _cmd_fix(config: Config, args) -> int:
    from codefixer.llm.client import AnthropicClient
    from codefixer.agents.debug_agent import DebugAgent
    from codefixer.agents.execution_agent import ExecutionAgent

    code_content = args.file.read_text(encoding="utf-8")
    code_file = CodeFile(path=args.file.name, content=code_content)

    exec_agent = ExecutionAgent(config)
    exec_result = exec_agent.execute(code=code_file)

    if exec_result.success:
        print("Code already passes with no errors.")
        return 0

    print(f"Execution failed (rc={exec_result.return_code})")
    print(f"STDERR: {exec_result.stderr[:500]}")

    llm = AnthropicClient(config)
    debug_agent = DebugAgent(config, llm)
    diagnosis = debug_agent.execute(
        code_files=[code_file],
        exec_result=exec_result,
    )

    print(f"\n--- Diagnosis ---")
    print(f"Type: {diagnosis.error_type}")
    print(f"Description: {diagnosis.description}")
    print(f"Confidence: {diagnosis.confidence}")

    if diagnosis.suggested_fix_code:
        fix_path = args.file.parent / f"{args.file.stem}_fixed.py"
        fix_path.write_text(diagnosis.suggested_fix_code, encoding="utf-8")
        print(f"\nFixed code written to {fix_path}")
    else:
        print("\nNo fix code was suggested.")

    return 0


def _cmd_review(config: Config, args) -> int:
    from codefixer.llm.client import AnthropicClient
    from codefixer.agents.review_agent import ReviewAgent

    code_content = args.file.read_text(encoding="utf-8")
    code_file = CodeFile(path=args.file.name, content=code_content)

    llm = AnthropicClient(config)
    review_agent = ReviewAgent(config, llm)
    result = review_agent.execute(code_files=[code_file])

    print(f"\n--- Code Review ---")
    print(f"Overall score: {result.overall_score:.0f}/100")
    print(f"Passes quality gate: {result.passes_quality_gate}")
    print(f"\nDimensions:")
    for d in result.dimensions:
        print(f"  {d.name}: {d.score:.0f}/100")
        if d.issues:
            print(f"    Issues: {', '.join(d.issues[:3])}")
        if d.suggestions:
            print(f"    Suggestions: {', '.join(d.suggestions[:2])}")
    print(f"\nSummary: {result.summary}")
    return 0


def _cmd_init() -> int:
    config_dir = Path.home() / ".codefixer"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_file = config_dir / "config.toml"
    if config_file.exists():
        print(f"Config already exists at {config_file}")
        return 0
    content = """[anthropic]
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
"""
    config_file.write_text(content, encoding="utf-8")
    print(f"Default config written to {config_file}")
    return 0
