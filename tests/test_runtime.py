"""Runtime tests: actions, conditions, endings and state round-trips."""

from __future__ import annotations

import pytest

from app.dsl.parser import parse
from app.engine.runtime import Runtime
from app.engine.state import GameState

STORY = """@title Runtime Test
@start intro

=== intro
Тёмная комната.

set has_lamp = true
add item lamp

> Взять лампу -> hall
> Уйти -> outside

=== hall
if has_lamp:
    > Открыть дверь -> good
else:
    > Идти в темноте -> bad

=== outside
Вы вышли на улицу.
end neutral_ending

=== good
Свет заливает комнату.
end good_ending

=== bad
Тьма смыкается.
end bad_ending
"""


def test_start_returns_view_and_state() -> None:
    runtime = Runtime(parse(STORY))
    view = runtime.start()
    assert view["node"] == "intro"
    assert "Тёмная комната" in view["text"]
    assert [choice["text"] for choice in view["choices"]] == ["Взять лампу", "Уйти"]
    assert view["state"]["variables"] == {"has_lamp": True}
    assert view["state"]["inventory"] == ["lamp"]
    assert view["ending"] is None


def test_walkthrough_reaches_good_ending() -> None:
    runtime = Runtime(parse(STORY))
    runtime.start()
    second = runtime.step(0)
    assert second["node"] == "hall"
    final = runtime.step(0)
    assert final["ending"] == "good_ending"
    assert final["node"] == "good"
    assert final["choices"] == []


def test_alternate_path_reaches_neutral_ending() -> None:
    runtime = Runtime(parse(STORY))
    runtime.start()
    final = runtime.step(1)
    assert final["ending"] == "neutral_ending"


def test_conditional_choices_follow_variables() -> None:
    source = """@start intro
=== intro
if flag:
    > A -> a
else:
    > B -> b

=== a
end good_ending

=== b
end bad_ending
"""
    runtime = Runtime(parse(source))
    view = runtime.start()
    assert [choice["text"] for choice in view["choices"]] == ["B"]


def test_condition_can_check_inventory() -> None:
    source = """@start intro
=== intro
add item lantern
if lantern:
    > Light -> lit
else:
    > Dark -> dark

=== lit
end good_ending

=== dark
end bad_ending
"""
    runtime = Runtime(parse(source))
    view = runtime.start()
    assert [choice["text"] for choice in view["choices"]] == ["Light"]


def test_remove_action_clears_inventory() -> None:
    source = """@start intro
=== intro
add item key
remove item key
end done
"""
    view = Runtime(parse(source)).start()
    assert view["state"]["inventory"] == []


def test_step_rejects_out_of_range_index() -> None:
    runtime = Runtime(parse(STORY))
    runtime.start()
    with pytest.raises(ValueError):
        runtime.step(5)


def test_state_payload_roundtrip() -> None:
    story = parse(STORY)
    runtime = Runtime(story)
    first = runtime.start()
    second = runtime.step(0)

    restored = GameState.from_payload(second["state"])
    resumed = Runtime(story, restored)
    view = resumed.view()
    assert view["node"] == second["node"]
    assert view["choices"] == second["choices"]
    assert resumed.step(0)["ending"] == "good_ending"


def test_state_payload_validation() -> None:
    with pytest.raises(ValueError):
        GameState.from_payload({"variables": [], "inventory": [], "current_node": "a"})
    with pytest.raises(ValueError):
        GameState.from_payload({"variables": {}, "inventory": [1], "current_node": "a"})
    with pytest.raises(ValueError):
        GameState.from_payload({"variables": {}, "inventory": []})


def test_unknown_start_raises() -> None:
    story = parse("@start nowhere\n=== other\nend done\n")
    with pytest.raises(ValueError):
        Runtime(story).start()


def test_history_is_tracked() -> None:
    runtime = Runtime(parse(STORY))
    runtime.start()
    runtime.step(0)
    assert runtime.state.history == ["intro", "hall"]
