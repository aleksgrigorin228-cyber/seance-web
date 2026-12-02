"""Line-oriented lexer for the Séance story DSL."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .errors import StorySyntaxError


class TokenKind(str, Enum):
    """Kinds of tokens produced by :class:`Lexer`."""

    META = "meta"
    NODE = "node"
    TEXT = "text"
    CHOICE = "choice"
    SET = "set"
    ADD = "add"
    REMOVE = "remove"
    IF = "if"
    ELSE = "else"
    END = "end"
    BLANK = "blank"


@dataclass(frozen=True, slots=True)
class Token:
    """A single DSL token with its source location."""

    kind: TokenKind
    value: str
    line: int
    indent: int = 0


class Lexer:
    """Turns story text into a flat list of tokens.

    The lexer is deliberately line-oriented: every DSL construct occupies a
    single line. Indentation is preserved on each token so the parser can
    understand ``if``/``else`` bodies.
    """

    def __init__(self, source: str = "<story>") -> None:
        self.source = source

    def tokenize(self, text: str) -> list[Token]:
        """Tokenize ``text`` and return tokens in source order."""

        tokens: list[Token] = []
        for lineno, raw_line in enumerate(text.splitlines(), start=1):
            if not raw_line.strip():
                tokens.append(Token(TokenKind.BLANK, "", lineno, _indent(raw_line)))
                continue
            stripped = raw_line.strip()
            if stripped.startswith("#"):
                # Comments are dropped entirely.
                continue
            indent = _indent(raw_line)
            tokens.append(self._classify(stripped, lineno, indent))
        return tokens

    def _classify(self, stripped: str, line: int, indent: int) -> Token:
        if stripped.startswith("==="):
            value = stripped[3:].strip()
            if not value:
                raise StorySyntaxError("после '===' ожидается идентификатор узла", line, self.source)
            return Token(TokenKind.NODE, value, line, indent)

        if stripped.startswith("@"):
            body = stripped[1:].strip()
            key, _, value = body.partition(" ")
            if not key or not value.strip():
                raise StorySyntaxError("ожидалось '@ключ значение'", line, self.source)
            return Token(TokenKind.META, f"{key.lower()}\x00{value.strip()}", line, indent)

        if stripped.startswith(">"):
            value = stripped[1:].strip()
            if not value:
                raise StorySyntaxError("пустой выбор: ожидалось '> текст -> узел'", line, self.source)
            return Token(TokenKind.CHOICE, value, line, indent)

        for prefix, kind, label in (
            ("set", TokenKind.SET, "set"),
            ("add", TokenKind.ADD, "add"),
            ("remove", TokenKind.REMOVE, "remove"),
            ("if", TokenKind.IF, "if"),
            ("end", TokenKind.END, "end"),
        ):
            if stripped == prefix or stripped.startswith(prefix + " "):
                value = stripped[len(prefix):].strip()
                if not value:
                    raise StorySyntaxError(
                        f"после '{label}' ожидается значение", line, self.source
                    )
                return Token(kind, value, line, indent)

        if stripped in {"else", "else:"}:
            return Token(TokenKind.ELSE, "", line, indent)

        return Token(TokenKind.TEXT, stripped, line, indent)


def _indent(line: str) -> int:
    """Return the visual indentation width, expanding tabs to four spaces."""

    expanded = line.expandtabs(4)
    return len(expanded) - len(expanded.lstrip(" "))


def tokenize(text: str, source: str = "<story>") -> list[Token]:
    """Convenience wrapper around :class:`Lexer`."""

    return Lexer(source).tokenize(text)
