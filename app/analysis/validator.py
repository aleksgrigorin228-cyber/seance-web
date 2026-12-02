"""Static analysis: broken links, dead ends, unreachable nodes and cycles."""

from __future__ import annotations

from collections import deque
from typing import Iterable, Iterator

from ..dsl.ast_nodes import Action, Block, Choice, Conditional, EndBlock, Node, Story
from ..dsl.errors import Issue


def walk_blocks(blocks: Iterable[Block]) -> Iterator[Block]:
    """Yield every block recursively, including conditional branches."""

    for block in blocks:
        yield block
        if isinstance(block, Conditional):
            yield from walk_blocks(block.then_blocks)
            yield from walk_blocks(block.else_blocks)


def story_edges(story: Story) -> dict[str, set[str]]:
    """Return all choice edges, ignoring conditions."""

    edges: dict[str, set[str]] = {node_id: set() for node_id in story.nodes}
    for node in story.nodes.values():
        for choice in node.choices():
            edges[node.id].add(choice.target)
    return edges


def reachable_nodes(story: Story) -> set[str]:
    """Return node ids reachable from ``@start``."""

    if story.start not in story.nodes:
        return set()
    edges = story_edges(story)
    seen = {story.start}
    queue = deque([story.start])
    while queue:
        node_id = queue.popleft()
        for target in edges.get(node_id, ()):
            if target in story.nodes and target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


def find_cycles(story: Story) -> set[str]:
    """Return every node that belongs to a cycle (a non-trivial SCC or self-loop)."""

    edges = story_edges(story)
    index_counter = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    cyclic: set[str] = set()

    def strongconnect(node_id: str) -> None:
        nonlocal index_counter
        indices[node_id] = index_counter
        lowlinks[node_id] = index_counter
        index_counter += 1
        stack.append(node_id)
        on_stack.add(node_id)

        for target in edges.get(node_id, ()):
            if target not in story.nodes:
                continue
            if target not in indices:
                strongconnect(target)
                lowlinks[node_id] = min(lowlinks[node_id], lowlinks[target])
            elif target in on_stack:
                lowlinks[node_id] = min(lowlinks[node_id], indices[target])

        if lowlinks[node_id] == indices[node_id]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                component.append(member)
                if member == node_id:
                    break
            if len(component) > 1:
                cyclic.update(component)
            elif node_id in edges.get(node_id, ()):
                cyclic.add(node_id)

    for node_id in story.nodes:
        if node_id not in indices:
            strongconnect(node_id)
    return cyclic


def _end_nodes(story: Story) -> set[str]:
    return {node.id for node in story.nodes.values() if node.end_block() is not None}


def _can_reach_ending(story: Story, edges: dict[str, set[str]]) -> set[str]:
    reverse: dict[str, set[str]] = {node_id: set() for node_id in story.nodes}
    for source, targets in edges.items():
        for target in targets:
            if target in reverse:
                reverse[target].add(source)
    seen = _end_nodes(story)
    queue = deque(seen)
    while queue:
        node_id = queue.popleft()
        for source in reverse.get(node_id, ()):
            if source not in seen:
                seen.add(source)
                queue.append(source)
    return seen


def _assigned_values(story: Story) -> tuple[set[str], set[str]]:
    variables: set[str] = set()
    items: set[str] = set()
    for node in story.nodes.values():
        for block in walk_blocks(node.blocks):
            if isinstance(block, Action):
                if block.kind == "set":
                    variables.add(block.name)
                elif block.kind == "add":
                    items.add(block.name)
    return variables, items


def _conditions(story: Story) -> Iterator[tuple[str, Conditional]]:
    for node in story.nodes.values():
        for block in walk_blocks(node.blocks):
            if isinstance(block, Conditional):
                yield node.id, block


def validate(story: Story) -> list[Issue]:
    """Validate a story and return all issues (errors and warnings)."""

    issues: list[Issue] = []
    if story.start not in story.nodes:
        issues.append(
            Issue(
                "error",
                f"стартовый узел '{story.start}' не найден",
                node_id=story.start,
            )
        )
        return issues

    edges = story_edges(story)

    # Broken references.
    for node in story.nodes.values():
        for choice in node.choices():
            if choice.target not in story.nodes:
                issues.append(
                    Issue(
                        "error",
                        f"битая ссылка: узел '{node.id}' ведёт в несуществующий '{choice.target}'",
                        node_id=node.id,
                        line=choice.line,
                    )
                )

    # Dead ends: no choices and no ending at all.
    for node in story.nodes.values():
        if not list(node.choices()) and node.end_block() is None:
            issues.append(
                Issue(
                    "error",
                    f"тупик: узел '{node.id}' не имеет ни выборов, ни концовки",
                    node_id=node.id,
                    line=node.line,
                )
            )

    reachable = reachable_nodes(story)

    # Unreachable nodes.
    for node in story.nodes.values():
        if node.id not in reachable:
            issues.append(
                Issue(
                    "warning",
                    f"недостижимый узел '{node.id}': нет пути от '@start {story.start}'",
                    node_id=node.id,
                    line=node.line,
                )
            )

    # Endings that cannot be reached.
    for ending, node_ids in story.endings().items():
        reachable_here = [node_id for node_id in node_ids if node_id in reachable]
        if not reachable_here:
            issues.append(
                Issue(
                    "warning",
                    f"концовка '{ending}' недостижима от '@start {story.start}'",
                    node_id=node_ids[0],
                )
            )

    # Cycles with no way out.
    cyclic = find_cycles(story)
    can_reach_end = _can_reach_ending(story, edges)
    trapped = cyclic - can_reach_end
    if trapped:
        # Report one issue per connected cyclic area, not per node.
        reported: set[str] = set()
        for node_id in sorted(trapped):
            if node_id in reported:
                continue
            component = _component(node_id, trapped, edges)
            reported.update(component)
            chain = " → ".join(sorted(component))
            issues.append(
                Issue(
                    "warning",
                    f"цикл без выхода: {chain}",
                    node_id=sorted(component)[0],
                )
            )

    # Conditions that can never become true.
    variables, items = _assigned_values(story)
    known = variables | items
    for node_id, block in _conditions(story):
        if block.condition not in known:
            issues.append(
                Issue(
                    "warning",
                    f"условие '{block.condition}' всегда ложно: значение нигде не задаётся",
                    node_id=node_id,
                    line=block.line,
                )
            )

    return issues


def _component(start: str, allowed: set[str], edges: dict[str, set[str]]) -> set[str]:
    """Collect the part of ``allowed`` reachable from ``start`` (either direction)."""

    seen = {start}
    queue = deque([start])
    while queue:
        node_id = queue.popleft()
        neighbours = set(edges.get(node_id, ()))
        for source, targets in edges.items():
            if node_id in targets:
                neighbours.add(source)
        for neighbour in neighbours:
            if neighbour in allowed and neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen
