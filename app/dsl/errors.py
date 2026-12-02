"""Error types and validation issues for Séance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence


@dataclass(frozen=True, slots=True)
class Issue:
    """A single validation finding."""

    level: str  # "error" | "warning"
    message: str
    node_id: str | None = None
    line: int | None = None

    @property
    def is_error(self) -> bool:
        return self.level == "error"


class StoryError(Exception):
    """Base class for all story-related failures."""


class StorySyntaxError(StoryError):
    """Raised when the DSL text cannot be parsed."""

    def __init__(self, message: str, line: int | None = None, source: str = "story") -> None:
        self.message = message
        self.line = line
        self.source = source
        super().__init__(str(self))

    def __str__(self) -> str:  # noqa: D105 - simple formatting
        if self.line is not None:
            return f"❌ {self.source}:{self.line} — {self.message}"
        return f"❌ {self.source} — {self.message}"


class StoryValidationError(StoryError):
    """Raised when a story contains blocking validation errors."""

    def __init__(self, issues: Sequence[Issue]) -> None:
        self.issues = list(issues)
        errors = [issue for issue in self.issues if issue.is_error]
        summary = "; ".join(issue.message for issue in errors) or "invalid story"
        super().__init__(f"❌ История не прошла валидацию: {summary}")


def has_errors(issues: Iterable[Issue]) -> bool:
    """Return ``True`` when at least one issue is an error."""

    return any(issue.is_error for issue in issues)
