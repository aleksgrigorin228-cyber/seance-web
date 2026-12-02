"""Stateless story runtime for the web app."""

from __future__ import annotations

from typing import Iterable

from ..dsl.ast_nodes import (
    Action,
    BlankBlock,
    Block,
    Choice,
    Conditional,
    EndBlock,
    Node,
    Story,
    TextBlock,
)
from .state import GameState


class Runtime:
    """Play a story with a client-supplied state and no server-side session."""

    def __init__(self, story: Story, state: GameState | None = None) -> None:
        self.story = story
        self.state = state or GameState()

    # ------------------------------------------------------------------ setup
    def start(self) -> dict:
        """Begin the story at its ``@start`` node and return the first view."""

        node = self.story.nodes.get(self.story.start)
        if node is None:
            raise ValueError(f"стартовый узел '{self.story.start}' не найден")
        self.state = GameState(current_node=node.id, history=[node.id])
        self._enter(node)
        return self.view()

    # ------------------------------------------------------------------- play
    def step(self, choice_index: int) -> dict:
        """Apply one choice (0-based index) and return the next view."""

        if self.state.ended:
            raise ValueError("история уже завершена")
        if not isinstance(choice_index, int):
            raise ValueError("choice_index должен быть целым числом")
        choices = self.choices()
        if not 0 <= choice_index < len(choices):
            raise ValueError(
                f"нет выбора с индексом {choice_index}: доступно {len(choices)}"
            )
        choice = choices[choice_index]
        node = self.story.nodes[choice.target]
        self.state.history.append(node.id)
        self.state.current_node = node.id
        self._enter(node)
        return self.view()

    # ------------------------------------------------------------------ views
    def view(self) -> dict:
        """Build the JSON response for the current node."""

        node = self._current_node()
        text, choices = self._render(node)
        return {
            "title": self.story.metadata.get("title") or "Séance",
            "state": self.state.to_payload(),
            "node": node.id,
            "text": text,
            "choices": [
                {"index": index, "text": choice.text}
                for index, choice in enumerate(choices)
            ],
            "ending": self.state.ending if self.state.ended else None,
        }

    def choices(self) -> list[Choice]:
        """Return the currently available choices."""

        if self.state.ended:
            return []
        _, choices = self._render(self._current_node())
        return choices

    # ----------------------------------------------------------------- helpers
    def _condition_true(self, name: str) -> bool:
        return bool(self.state.variables.get(name, False)) or name in self.state.inventory

    def _apply_actions(self, blocks: Iterable[Block]) -> None:
        for block in blocks:
            if isinstance(block, Action):
                if block.kind == "set":
                    self.state.variables[block.name] = block.value
                elif block.kind == "add":
                    self.state.inventory.add(block.name)
                elif block.kind == "remove":
                    self.state.inventory.discard(block.name)
            elif isinstance(block, Conditional):
                branch = (
                    block.then_blocks
                    if self._condition_true(block.condition)
                    else block.else_blocks
                )
                self._apply_actions(branch)

    def _visible_end(self, blocks: Iterable[Block]) -> EndBlock | None:
        for block in blocks:
            if isinstance(block, EndBlock):
                return block
            if isinstance(block, Conditional):
                branch = (
                    block.then_blocks
                    if self._condition_true(block.condition)
                    else block.else_blocks
                )
                found = self._visible_end(branch)
                if found is not None:
                    return found
        return None

    def _collect(self, blocks: Iterable[Block]) -> tuple[list[str], list[Choice]]:
        lines: list[str] = []
        choices: list[Choice] = []
        for block in blocks:
            if isinstance(block, TextBlock):
                lines.append(block.text)
            elif isinstance(block, BlankBlock):
                lines.append("")
            elif isinstance(block, Choice):
                choices.append(block)
            elif isinstance(block, Conditional):
                branch = (
                    block.then_blocks
                    if self._condition_true(block.condition)
                    else block.else_blocks
                )
                branch_lines, branch_choices = self._collect(branch)
                lines.extend(branch_lines)
                choices.extend(branch_choices)
        return lines, choices

    def _render(self, node: Node) -> tuple[str, list[Choice]]:
        lines, choices = self._collect(node.blocks)
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        text = "\n".join(lines)
        while "\n\n\n" in text:
            text = text.replace("\n\n\n", "\n\n")
        return text, choices

    def _enter(self, node: Node) -> None:
        self._apply_actions(node.blocks)
        marker = self._visible_end(node.blocks)
        if marker is not None:
            self.state.ended = True
            self.state.ending = marker.ending

    def _current_node(self) -> Node:
        if self.state.current_node is None:
            raise ValueError("state.current_node не задан")
        node = self.story.nodes.get(self.state.current_node)
        if node is None:
            raise ValueError(f"узел '{self.state.current_node}' не существует")
        return node
