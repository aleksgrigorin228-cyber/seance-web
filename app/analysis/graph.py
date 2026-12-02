"""ASCII renderer for the story graph."""

from __future__ import annotations

from collections import deque

from ..dsl.ast_nodes import Story
from .validator import find_cycles, story_edges


def compute_layers(story: Story) -> dict[str, int]:
    """Assign each node a BFS layer starting from ``@start``.

    Unreachable nodes are placed on a separate layer after the reachable ones.
    """

    if story.start not in story.nodes:
        return {node_id: 0 for node_id in story.nodes}

    edges = story_edges(story)
    layers: dict[str, int] = {story.start: 0}
    queue = deque([story.start])
    while queue:
        node_id = queue.popleft()
        for target in sorted(edges.get(node_id, ())):
            if target in story.nodes and target not in layers:
                layers[target] = layers[node_id] + 1
                queue.append(target)

    if len(layers) < len(story.nodes):
        last_layer = max(layers.values(), default=0)
        for node_id in story.nodes:
            if node_id not in layers:
                layers[node_id] = last_layer + 1
    return layers


def render_graph(story: Story, width: int = 100) -> str:
    """Render the story as a layered ASCII graph."""

    layers = compute_layers(story)
    edges = story_edges(story)
    cyclic = find_cycles(story)
    groups: dict[int, list[str]] = {}
    for node_id, layer in layers.items():
        groups.setdefault(layer, []).append(node_id)
    for node_ids in groups.values():
        node_ids.sort()

    boxes_use = _boxes_fit(story, groups, width)
    lines: list[str] = []
    for layer in sorted(groups):
        node_ids = groups[layer]
        header = f"Слой {layer}:"
        if layer == max(groups) and any(
            node_id not in compute_layers(story) or False for node_id in node_ids
        ):
            header = f"Слой {layer} (недостижимые):"
        lines.append(header)
        if boxes_use:
            lines.extend(_render_box_row(story, node_ids, cyclic))
        else:
            lines.append("  " + ", ".join(node_ids))
        lines.extend(_render_edges(story, node_ids, layers, edges, cyclic))
        lines.append("")
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _boxes_fit(story: Story, groups: dict[int, list[str]], width: int) -> bool:
    for node_ids in groups.values():
        labels = [_label(story, node_id, set()) for node_id in node_ids]
        row_width = sum(len(label) + 4 for label in labels) + 2 * (len(labels) - 1)
        if row_width > width:
            return False
    return True


def _label(story: Story, node_id: str, cyclic: set[str]) -> str:
    label = node_id
    if node_id in cyclic:
        label += " ↻"
    if story.nodes[node_id].end_block() is not None:
        label += " ⏹"
    return label


def _render_box_row(story: Story, node_ids: list[str], cyclic: set[str]) -> list[str]:
    boxes: list[tuple[str, str, str]] = []
    for node_id in node_ids:
        label = _label(story, node_id, cyclic)
        inner = len(label) + 2
        top = "┌" + "─" * inner + "┐"
        middle = "│ " + label + " │"
        bottom = "└" + "─" * inner + "┘"
        boxes.append((top, middle, bottom))
    top = "  ".join(box[0] for box in boxes)
    middle = "  ".join(box[1] for box in boxes)
    bottom = "  ".join(box[2] for box in boxes)
    return [top, middle, bottom]


def _render_edges(
    story: Story,
    node_ids: list[str],
    layers: dict[str, int],
    edges: dict[str, set[str]],
    cyclic: set[str],
) -> list[str]:
    lines: list[str] = []
    for node_id in node_ids:
        targets = sorted(edges.get(node_id, ()))
        if not targets:
            continue
        for index, target in enumerate(targets):
            is_back = layers.get(target, 0) <= layers.get(node_id, 0)
            arrow = "┄┄▶" if is_back else "──▶"
            marker = " ↻" if target in cyclic else ""
            prefix = f"  {node_id} " if index == 0 else " " * (len(node_id) + 3)
            branch = "├" if index < len(targets) - 1 else "└"
            layer = layers.get(target, "?")
            lines.append(f"{prefix}{branch}{arrow} {target}{marker} (слой {layer})")
    return lines
