"""Parser and lexer tests."""

from __future__ import annotations

import pytest

from app.dsl.ast_nodes import Action, Choice, Conditional, EndBlock, TextBlock
from app.dsl.errors import StorySyntaxError
from app.dsl.parser import parse

SIMPLE = """@title Test Story
@author Tester
@start intro

=== intro
Hello world.

> Go -> hall

=== hall
Bye.
end good_ending
"""


def line_of(source: str, fragment: str) -> int:
    for number, line in enumerate(source.splitlines(), start=1):
        if fragment in line:
            return number
    raise AssertionError(f"fragment {fragment!r} not found")


def test_metadata_and_start() -> None:
    story = parse(SIMPLE)
    assert story.metadata["title"] == "Test Story"
    assert story.metadata["author"] == "Tester"
    assert story.start == "intro"
    assert set(story.nodes) == {"intro", "hall"}


def test_text_and_choice_blocks() -> None:
    story = parse(SIMPLE)
    intro = story.nodes["intro"]
    texts = [block for block in intro.blocks if isinstance(block, TextBlock)]
    choices = [block for block in intro.blocks if isinstance(block, Choice)]
    assert [text.text for text in texts] == ["Hello world."]
    assert len(choices) == 1
    assert choices[0].text == "Go"
    assert choices[0].target == "hall"


def test_actions_and_literals() -> None:
    source = """@start intro
=== intro
set flag = true
set count = 42
set ratio = 3.5
set name = "Séance"
add item lantern
remove item lantern
end done
"""
    story = parse(source)
    actions = [block for block in story.nodes["intro"].blocks if isinstance(block, Action)]
    assert [(action.kind, action.name, action.value) for action in actions] == [
        ("set", "flag", True),
        ("set", "count", 42),
        ("set", "ratio", 3.5),
        ("set", "name", "Séance"),
        ("add", "lantern", None),
        ("remove", "lantern", None),
    ]


def test_conditional_then_else() -> None:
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
    story = parse(source)
    conditional = next(
        block for block in story.nodes["intro"].blocks if isinstance(block, Conditional)
    )
    assert conditional.condition == "has_key"
    assert [choice.target for choice in conditional.then_blocks if isinstance(choice, Choice)] == ["open"]
    assert [choice.target for choice in conditional.else_blocks if isinstance(choice, Choice)] == ["leave"]


def test_end_block() -> None:
    story = parse(SIMPLE)
    marker = next(
        block for block in story.nodes["hall"].blocks if isinstance(block, EndBlock)
    )
    assert marker.ending == "good_ending"


def test_missing_start_raises() -> None:
    with pytest.raises(StorySyntaxError) as info:
        parse("=== intro\nend good\n")
    assert "start" in str(info.value)


def test_choice_without_arrow_reports_line() -> None:
    source = """@start intro
=== intro
> Open door
"""
    with pytest.raises(StorySyntaxError) as info:
        parse(source)
    assert info.value.line == line_of(source, "> Open door")
    assert "->" in info.value.message


def test_duplicate_node_reports_line() -> None:
    source = """@start a
=== a
end one
=== a
end two
"""
    with pytest.raises(StorySyntaxError) as info:
        parse(source)
    assert info.value.line == 4
    assert "уже определён" in info.value.message


def test_invalid_set_value_reports_line() -> None:
    source = """@start a
=== a
set mood = unquoted
end done
"""
    with pytest.raises(StorySyntaxError) as info:
        parse(source)
    assert info.value.line == line_of(source, "set mood")


def test_nested_if_is_rejected() -> None:
    source = """@start a
=== a
if outer:
    if inner:
        > Go -> a
end done
"""
    with pytest.raises(StorySyntaxError) as info:
        parse(source)
    assert info.value.line == line_of(source, "if inner")
    assert "вложенные" in info.value.message


def test_else_without_if_is_rejected() -> None:
    source = """@start a
=== a
else:
    > Go -> a
"""
    with pytest.raises(StorySyntaxError) as info:
        parse(source)
    assert info.value.line == line_of(source, "else:")


def test_invalid_node_identifier_reports_line() -> None:
    source = """@start Bad Node
=== Bad Node
end done
"""
    with pytest.raises(StorySyntaxError) as info:
        parse(source)
    assert info.value.line == line_of(source, "=== Bad Node")
    assert "идентификатор" in info.value.message
