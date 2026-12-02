"""Dataclass-based AST for the Séance story DSL."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, TypeAlias


@dataclass(slots=True)
class TextBlock:
    """A single line of narrative text."""

    text: str
    line: int = 0


@dataclass(slots=True)
class BlankBlock:
    """A blank line, used as a paragraph separator."""

    line: int = 0


@dataclass(slots=True)
class Action:
    """A state change: ``set``, ``add`` or ``remove``."""

    kind: str  # "set" | "add" | "remove"
    name: str
    value: Any = None
    line: int = 0


@dataclass(slots=True)
class Choice:
    """A player-facing choice that jumps to ``target``."""

    text: str
    target: str
    line: int = 0


@dataclass(slots=True)
class Conditional:
    """An ``if``/``else`` block. Conditions may not nest."""

    condition: str
    then_blocks: list["Block"]
    else_blocks: list["Block"] = field(default_factory=list)
    line: int = 0


@dataclass(slots=True)
class EndBlock:
    """Marks the terminal node with a named ending."""

    ending: str
    line: int = 0


Block: TypeAlias = TextBlock | BlankBlock | Action | Choice | Conditional | EndBlock


@dataclass(slots=True)
class Node:
    """A story node."""

    id: str
    blocks: list[Block]
    line: int = 0

    def choices(self) -> Iterator[Choice]:
        """Yield every choice in document order, including conditional ones."""

        yield from _walk_choices(self.blocks)

    def end_block(self) -> EndBlock | None:
        """Return the first terminal marker in this node, if any."""

        return _find_end(self.blocks)


@dataclass(slots=True)
class Story:
    """A parsed story: metadata plus nodes."""

    metadata: dict[str, str]
    nodes: dict[str, Node]
    start: str
    path: str | None = None

    def node(self, node_id: str) -> Node:
        """Return a node by id, raising :class:`KeyError` when missing."""

        return self.nodes[node_id]

    def iter_choices(self) -> Iterator[tuple[str, Choice]]:
        """Yield ``(node_id, choice)`` pairs for the whole story."""

        for node in self.nodes.values():
            for choice in node.choices():
                yield node.id, choice

    def endings(self) -> dict[str, list[str]]:
        """Map ending id to the nodes that declare it."""

        result: dict[str, list[str]] = {}
        for node in self.nodes.values():
            marker = node.end_block()
            if marker is not None:
                result.setdefault(marker.ending, []).append(node.id)
        return result


def _walk_choices(blocks: list[Block]) -> Iterator[Choice]:
    for block in blocks:
        if isinstance(block, Choice):
            yield block
        elif isinstance(block, Conditional):
            yield from _walk_choices(block.then_blocks)
            yield from _walk_choices(block.else_blocks)


def _find_end(blocks: list[Block]) -> EndBlock | None:
    for block in blocks:
        if isinstance(block, EndBlock):
            return block
        if isinstance(block, Conditional):
            found = _find_end(block.then_blocks) or _find_end(block.else_blocks)
            if found is not None:
                return found
    return None
