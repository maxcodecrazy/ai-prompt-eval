"""Atomic pass/fail checks for a model answer."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

# ATX headings require a space after the hashes. An optional closing
# sequence of hashes is ignored when comparing section titles.
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*\S)[ \t]*$")
_CLOSING_HASHES = re.compile(r"[ \t]+#*[ \t]*$")
_BULLET = re.compile(r"^[ \t]*[-*+][ \t]+\S")


class RubricError(ValueError):
    """The rubric JSON is missing a field or uses a value the scorer cannot apply."""


@dataclass(frozen=True)
class Check:
    id: str
    kind: str
    max_words: int | None = None
    heading: str | None = None
    section: str | None = None
    count: int | None = None


@dataclass(frozen=True)
class Rubric:
    name: str
    checks: tuple[Check, ...]


@dataclass(frozen=True)
class CheckResult:
    id: str
    passed: bool
    detail: str


def load_rubric(path: Path) -> Rubric:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RubricError(f"could not read rubric: {exc.strerror or exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RubricError(
            f"rubric is not valid JSON ({exc.msg} at line {exc.lineno})"
        ) from exc
    if not isinstance(data, dict):
        raise RubricError("rubric must be a JSON object")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise RubricError("rubric name must be a non-empty string")
    checks_raw = data.get("checks")
    if not isinstance(checks_raw, list) or not checks_raw:
        raise RubricError("rubric checks must be a non-empty list")
    checks: list[Check] = []
    seen: set[str] = set()
    for index, item in enumerate(checks_raw):
        checks.append(_parse_check(index, item, seen))
    return Rubric(name=name.strip(), checks=tuple(checks))


def score_answer(answer: str, rubric: Rubric) -> list[CheckResult]:
    results: list[CheckResult] = []
    for check in rubric.checks:
        if check.kind == "word_limit":
            results.append(_word_limit(answer, check))
        elif check.kind == "required_section":
            results.append(_required_section(answer, check))
        elif check.kind == "exact_bullet_count":
            results.append(_exact_bullet_count(answer, check))
        else:
            raise RubricError(f"unknown check type: {check.kind}")
    return results


def _parse_check(index: int, item: object, seen: set[str]) -> Check:
    where = f"checks[{index}]"
    if not isinstance(item, dict):
        raise RubricError(f"{where} must be a JSON object")
    check_id = item.get("id")
    if not isinstance(check_id, str) or not check_id.strip():
        raise RubricError(f"{where}.id must be a non-empty string")
    check_id = check_id.strip()
    if check_id in seen:
        raise RubricError(f"duplicate check id: {check_id}")
    seen.add(check_id)
    kind = item.get("type")
    if kind == "word_limit":
        return Check(id=check_id, kind=kind, max_words=_require_count(item, "max_words", where))
    if kind == "required_section":
        return Check(id=check_id, kind=kind, heading=_require_text(item, "heading", where))
    if kind == "exact_bullet_count":
        section = item.get("section", None)
        if section is not None:
            section = _require_text(item, "section", where)
        return Check(
            id=check_id,
            kind=kind,
            section=section,
            count=_require_count(item, "count", where),
        )
    if not isinstance(kind, str):
        raise RubricError(f"{where}.type must be a string")
    raise RubricError(
        f"{where}.type must be word_limit, required_section, or exact_bullet_count"
    )


def _require_text(item: dict, field: str, where: str) -> str:
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise RubricError(f"{where}.{field} must be a non-empty string")
    return value.strip()


def _require_count(item: dict, field: str, where: str) -> int:
    value = item.get(field)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RubricError(f"{where}.{field} must be an integer >= 0")
    return value


def _word_limit(answer: str, check: Check) -> CheckResult:
    assert check.max_words is not None
    found = len(answer.split())
    return CheckResult(
        id=check.id,
        passed=found <= check.max_words,
        detail=f"{found} words (limit {check.max_words})",
    )


def _required_section(answer: str, check: Check) -> CheckResult:
    assert check.heading is not None
    found = _find_heading(answer.splitlines(), check.heading) is not None
    state = "found" if found else "missing"
    return CheckResult(
        id=check.id,
        passed=found,
        detail=f'{state} section "{check.heading}"',
    )


def _exact_bullet_count(answer: str, check: Check) -> CheckResult:
    assert check.count is not None
    lines = answer.splitlines()
    if check.section is None:
        found = _count_bullets(lines)
        return CheckResult(
            id=check.id,
            passed=found == check.count,
            detail=f"{found} bullets (expected {check.count})",
        )
    span = _section_span(lines, check.section)
    if span is None:
        return CheckResult(
            id=check.id,
            passed=False,
            detail=f'missing section "{check.section}"',
        )
    start, end = span
    found = _count_bullets(lines[start:end])
    return CheckResult(
        id=check.id,
        passed=found == check.count,
        detail=f'{found} bullets in section "{check.section}" (expected {check.count})',
    )


def _heading_title(line: str) -> tuple[int, str] | None:
    match = _HEADING.match(line)
    if match is None:
        return None
    title = _CLOSING_HASHES.sub("", match.group(2)).strip()
    return len(match.group(1)), title


def _find_heading(lines: list[str], title: str) -> int | None:
    target = title.casefold()
    for index, line in enumerate(lines):
        parsed = _heading_title(line)
        if parsed is not None and parsed[1].casefold() == target:
            return index
    return None


def _section_span(lines: list[str], title: str) -> tuple[int, int] | None:
    """Lines after the first matching heading, up to the next heading of equal or higher rank.

    A nested heading (more hashes) stays inside the section, so its bullets count.
    """
    start_at = _find_heading(lines, title)
    if start_at is None:
        return None
    parsed = _heading_title(lines[start_at])
    assert parsed is not None
    level = parsed[0]
    end = len(lines)
    for index in range(start_at + 1, len(lines)):
        nxt = _heading_title(lines[index])
        if nxt is not None and nxt[0] <= level:
            end = index
            break
    return start_at + 1, end


def _count_bullets(lines: list[str]) -> int:
    return sum(1 for line in lines if _BULLET.match(line))
