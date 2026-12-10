"""Command-line entry for the rubric scorer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from prompt_eval.score import CheckResult, RubricError, load_rubric, score_answer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="prompt_eval",
        description="Score a model answer against atomic pass/fail rubric checks.",
    )
    parser.add_argument("--answer", required=True, type=Path, help="model answer to score")
    parser.add_argument("--rubric", required=True, type=Path, help="rubric JSON file")
    args = parser.parse_args(argv)
    try:
        answer = args.answer.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"error: could not read answer: {exc.strerror or exc}", file=sys.stderr)
        return 2
    try:
        rubric = load_rubric(args.rubric)
        results = score_answer(answer, rubric)
    except RubricError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(format_report(rubric.name, results))
    passed = sum(1 for result in results if result.passed)
    return 0 if passed == len(results) else 1


def format_report(name: str, results: list[CheckResult]) -> str:
    width = max(len(result.id) for result in results)
    lines = [name]
    for result in results:
        mark = "PASS" if result.passed else "FAIL"
        lines.append(f"{mark}  {result.id.ljust(width)}  {result.detail}")
    passed = sum(1 for result in results if result.passed)
    lines.append(f"{passed}/{len(results)} checks passed")
    return "\n".join(lines)
