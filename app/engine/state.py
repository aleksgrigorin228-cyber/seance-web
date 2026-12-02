"""Stateless game state for Séance Web."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


JsonScalar = bool | int | float | str


@dataclass(slots=True)
class GameState:
    """Everything the server needs to continue a story.

    Only :meth:`to_payload` is sent to the client; the client sends that
    payload back on every step. The server never stores sessions.
    """

    variables: dict[str, JsonScalar] = field(default_factory=dict)
    inventory: set[str] = field(default_factory=set)
    current_node: str | None = None
    history: list[str] = field(default_factory=list)
    ended: bool = False
    ending: str | None = None

    def to_payload(self) -> dict[str, Any]:
        """Serialize the client-visible part of the state."""

        return {
            "variables": dict(self.variables),
            "inventory": sorted(self.inventory),
            "current_node": self.current_node,
        }

    @classmethod
    def from_payload(cls, payload: Any) -> "GameState":
        """Validate and rebuild a state received from the client."""

        if not isinstance(payload, dict):
            raise ValueError("state должен быть JSON-объектом")
        variables = payload.get("variables", {})
        if not isinstance(variables, dict):
            raise ValueError("state.variables должен быть объектом")
        for key, value in variables.items():
            if not isinstance(key, str):
                raise ValueError("ключи state.variables должны быть строками")
            if not isinstance(value, (bool, int, float, str)):
                raise ValueError("значения state.variables должны быть скалярами")
        inventory = payload.get("inventory", [])
        if not isinstance(inventory, list) or not all(
            isinstance(item, str) for item in inventory
        ):
            raise ValueError("state.inventory должен быть списком строк")
        current_node = payload.get("current_node")
        if not isinstance(current_node, str) or not current_node:
            raise ValueError("state.current_node должен быть непустой строкой")
        return cls(
            variables=dict(variables),
            inventory=set(inventory),
            current_node=current_node,
            history=[current_node],
        )
