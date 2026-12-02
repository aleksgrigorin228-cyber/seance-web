"""Validator tests: dead ends, broken refs, orphans, cycles, conditions."""

from __future__ import annotations

from app.analysis.validator import find_cycles, reachable_nodes, validate
from app.dsl.errors import has_errors
from app.dsl.parser import parse

CLEAN = """@title Clean
@start intro

=== intro
Hello.
> Go -> finish

=== finish
Bye.
end good_ending
"""


def messages(issues) -> str:
    return "\n".join(issue.message for issue in issues)


def test_clean_story_has_no_issues() -> None:
    issues = validate(parse(CLEAN))
    assert issues == []


def test_dead_end_is_an_error() -> None:
    story = parse("@start intro\n=== intro\nJust text.\n")
    issues = validate(story)
    assert has_errors(issues)
    assert "тупик" in messages(issues)


def test_broken_reference_reports_line() -> None:
    source = """@start intro
=== intro
> Go -> missing
"""
    issues = validate(parse(source))
    broken = [issue for issue in issues if "битая ссылка" in issue.message]
    assert broken and broken[0].line == 3


def test_unreachable_node_is_a_warning() -> None:
    source = """@start intro
=== intro
end good_ending

=== orphan
end bad_ending
"""
    issues = validate(parse(source))
    assert any(
        issue.level == "warning" and issue.node_id == "orphan" for issue in issues
    )
    assert not has_errors(issues)


def test_cycle_without_exit_is_a_warning() -> None:
    source = """@start a
=== a
> To b -> b

=== b
> Back -> a
"""
    story = parse(source)
    issues = validate(story)
    assert set(find_cycles(story)) == {"a", "b"}
    assert any("цикл" in issue.message for issue in issues)
    assert not has_errors(issues)


def test_cycle_with_exit_has_no_warning() -> None:
    source = """@start a
=== a
> Loop -> b
> Finish -> done

=== b
> Back -> a

=== done
end good_ending
"""
    issues = validate(parse(source))
    assert not any("цикл" in issue.message for issue in issues)


def test_unreachable_ending_is_a_warning() -> None:
    source = """@start intro
=== intro
end good_ending

=== hidden
end secret_ending
"""
    issues = validate(parse(source))
    assert any("secret_ending" in issue.message for issue in issues)


def test_impossible_condition_is_a_warning() -> None:
    source = """@start intro
=== intro
if has_key:
    > Open -> open
else:
    > Leave -> leave

=== open
end good_ending

=== leave
end bad_ending
"""
    issues = validate(parse(source))
    assert any("всегда ложно" in issue.message for issue in issues)


def test_condition_known_from_inventory_is_not_flagged() -> None:
    source = """@start intro
=== intro
add item key
if key:
    > Open -> open
else:
    > Leave -> leave

=== open
end good_ending

=== leave
end bad_ending
"""
    issues = validate(parse(source))
    assert not any("всегда ложно" in issue.message for issue in issues)


def test_missing_start_node_is_an_error() -> None:
    issues = validate(parse("@start nope\n=== intro\nend good_ending\n"))
    assert has_errors(issues)
    assert "не найден" in messages(issues)


def test_reachable_nodes_from_start() -> None:
    story = parse(CLEAN)
    assert reachable_nodes(story) == {"intro", "finish"}
