"""Tests for atomic rubric checks and the CLI exit codes."""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from prompt_eval.cli import main
from prompt_eval.score import RubricError, load_rubric, score_answer

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "samples" / "gold_answer.md"
RUBRIC = ROOT / "samples" / "rubric.json"


def _rubric(**overrides: object) -> object:
    data: dict = {
        "name": "fixture",
        "checks": [
            {"id": "words", "type": "word_limit", "max_words": 5},
        ],
    }
    data.update(overrides)
    return data


class ScoreTests(unittest.TestCase):
    def test_gold_answer_passes_sample_rubric(self) -> None:
        rubric = load_rubric(RUBRIC)
        results = score_answer(GOLD.read_text(encoding="utf-8"), rubric)
        self.assertEqual([result.id for result in results], [
            "within-word-limit",
            "has-limits-section",
            "four-change-bullets",
        ])
        self.assertTrue(all(result.passed for result in results))
        self.assertEqual(results[2].detail, '4 bullets in section "Changes" (expected 4)')

    def test_word_limit_is_inclusive_and_counts_markers(self) -> None:
        rubric = load_rubric_from(_rubric())
        exact = score_answer("one two three four five", rubric)[0]
        over = score_answer("one two three four five six", rubric)[0]
        self.assertTrue(exact.passed)
        self.assertFalse(over.passed)
        marked = score_answer("# Title\n\n- bullet", load_rubric_from(_rubric(checks=[
            {"id": "words", "type": "word_limit", "max_words": 2},
        ])))[0]
        self.assertFalse(marked.passed)
        self.assertEqual(marked.detail, "4 words (limit 2)")

    def test_required_section_ignores_case_and_closing_hashes(self) -> None:
        rubric = load_rubric_from(_rubric(checks=[
            {"id": "limits", "type": "required_section", "heading": "Limits"},
        ]))
        passed = score_answer("## limits ##\n\nshort", rubric)[0]
        missed = score_answer("## Limitations\n\nstill short", rubric)[0]
        self.assertTrue(passed.passed)
        self.assertFalse(missed.passed)
        self.assertEqual(missed.detail, 'missing section "Limits"')

    def test_bullet_count_includes_nested_section_only(self) -> None:
        answer = "\n".join([
            "## Changes",
            "- one",
            "### Notes",
            "* two",
            "+ three",
            "## Limits",
            "- not counted",
        ])
        rubric = load_rubric_from(_rubric(checks=[
            {
                "id": "bullets",
                "type": "exact_bullet_count",
                "section": "Changes",
                "count": 3,
            },
        ]))
        result = score_answer(answer, rubric)[0]
        self.assertTrue(result.passed)

    def test_missing_section_fails_bullet_count(self) -> None:
        rubric = load_rubric_from(_rubric(checks=[
            {"id": "bullets", "type": "exact_bullet_count", "section": "Changes", "count": 1},
        ]))
        result = score_answer("- orphan bullet", rubric)[0]
        self.assertFalse(result.passed)
        self.assertEqual(result.detail, 'missing section "Changes"')

    def test_document_wide_bullet_count(self) -> None:
        rubric = load_rubric_from(_rubric(checks=[
            {"id": "bullets", "type": "exact_bullet_count", "count": 2},
        ]))
        result = score_answer("- a\n1. numbered\n* b\n", rubric)[0]
        self.assertTrue(result.passed)
        self.assertEqual(result.detail, "2 bullets (expected 2)")

    def test_rubric_rejects_unknown_type_and_bool_count(self) -> None:
        with self.assertRaises(RubricError):
            load_rubric_from(_rubric(checks=[{"id": "x", "type": "regex"}]))
        with self.assertRaises(RubricError):
            load_rubric_from(_rubric(checks=[
                {"id": "words", "type": "word_limit", "max_words": True},
            ]))


class CliTests(unittest.TestCase):
    def test_gold_sample_exits_zero(self) -> None:
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = main(["--answer", str(GOLD), "--rubric", str(RUBRIC)])
        self.assertEqual(code, 0)
        self.assertIn("3/3 checks passed", stdout.getvalue())
        self.assertIn("PASS  within-word-limit", stdout.getvalue())

    def test_failed_check_exits_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            answer = Path(tmp) / "answer.md"
            rubric = Path(tmp) / "rubric.json"
            answer.write_text("too many words here now please", encoding="utf-8")
            rubric.write_text(json.dumps(_rubric()), encoding="utf-8")
            stdout = StringIO()
            with redirect_stdout(stdout):
                code = main(["--answer", str(answer), "--rubric", str(rubric)])
        self.assertEqual(code, 1)
        self.assertIn("FAIL  words", stdout.getvalue())
        self.assertIn("0/1 checks passed", stdout.getvalue())

    def test_bad_rubric_exits_two(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            answer = Path(tmp) / "answer.md"
            rubric = Path(tmp) / "rubric.json"
            answer.write_text("hello", encoding="utf-8")
            rubric.write_text("{", encoding="utf-8")
            stderr = StringIO()
            with redirect_stderr(stderr):
                code = main(["--answer", str(answer), "--rubric", str(rubric)])
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", stderr.getvalue())


def load_rubric_from(data: object):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "rubric.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return load_rubric(path)


if __name__ == "__main__":
    unittest.main()
