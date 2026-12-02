"""Recursive-descent parser for the Séance story DSL."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .ast_nodes import (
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
from .errors import StorySyntaxError
from .lexer import Token, TokenKind, tokenize

NODE_ID_RE = re.compile(r"^[a-z0-9_]+$")
VARIABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SET_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$")
INT_RE = re.compile(r"^[+-]?\d+$")
FLOAT_RE = re.compile(r"^[+-]?\d+\.\d+$")


class Parser:
    """Builds a :class:`Story` AST from lexer tokens."""

    def __init__(self, source: str = "<story>") -> None:
        self.source = source

    def parse(self, text: str) -> Story:
        """Parse DSL ``text`` into a story."""

        return self.parse_tokens(tokenize(text, self.source))

    def parse_tokens(self, tokens: list[Token]) -> Story:
        """Parse an already-tokenized story."""

        metadata: dict[str, str] = {}
        nodes: dict[str, Node] = {}
        index = 0
        current: Node | None = None

        while index < len(tokens):
            token = tokens[index]
            if token.kind is TokenKind.BLANK:
                index += 1
                continue
            if token.kind is TokenKind.META:
                if current is not None:
                    raise StorySyntaxError(
                        "метаданные должны находиться в начале файла",
                        token.line,
                        self.source,
                    )
                key, _, value = token.value.partition("\x00")
                metadata[key] = value
                index += 1
                continue
            if token.kind is TokenKind.NODE:
                current = self._parse_node(tokens, index)
                if current.id in nodes:
                    raise StorySyntaxError(
                        f"узел '{current.id}' уже определён",
                        token.line,
                        self.source,
                    )
                nodes[current.id] = current
                index = self._next_node_index(tokens, index + 1)
                continue
            raise StorySyntaxError(
                "ожидалось объявление узла '=== node_id'",
                token.line,
                self.source,
            )

        if "start" not in metadata:
            raise StorySyntaxError(
                "не задан стартовый узел: добавьте '@start node_id'",
                None,
                self.source,
            )
        start = metadata["start"]
        if not NODE_ID_RE.match(start):
            raise StorySyntaxError(
                f"некорректный идентификатор стартового узла '{start}'",
                None,
                self.source,
            )
        if not nodes:
            raise StorySyntaxError("история не содержит ни одного узла", None, self.source)
        return Story(metadata=metadata, nodes=nodes, start=start, path=None)

    def _parse_node(self, tokens: list[Token], index: int) -> Node:
        token = tokens[index]
        node_id = token.value
        if not NODE_ID_RE.match(node_id):
            raise StorySyntaxError(
                f"некорректный идентификатор узла '{node_id}': "
                "допустимы только a-z, 0-9 и _",
                token.line,
                self.source,
            )
        end = self._next_node_index(tokens, index + 1)
        body = tokens[index + 1:end]
        blocks = self._parse_blocks(body, base_indent=-1, in_conditional=False)
        return Node(id=node_id, blocks=blocks, line=token.line)

    def _next_node_index(self, tokens: list[Token], index: int) -> int:
        while index < len(tokens):
            if tokens[index].kind is TokenKind.NODE:
                return index
            index += 1
        return len(tokens)

    def _parse_blocks(
        self, tokens: list[Token], base_indent: int, in_conditional: bool
    ) -> list[Block]:
        blocks: list[Block] = []
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token.kind is TokenKind.BLANK:
                blocks.append(BlankBlock(line=token.line))
                index += 1
                continue
            if token.kind is TokenKind.TEXT:
                blocks.append(TextBlock(text=token.value, line=token.line))
                index += 1
                continue
            if token.kind is TokenKind.CHOICE:
                blocks.append(self._parse_choice(token))
                index += 1
                continue
            if token.kind in {TokenKind.SET, TokenKind.ADD, TokenKind.REMOVE}:
                blocks.append(self._parse_action(token))
                index += 1
                continue
            if token.kind is TokenKind.END:
                blocks.append(self._parse_end(token))
                index += 1
                continue
            if token.kind is TokenKind.IF:
                if in_conditional:
                    raise StorySyntaxError(
                        "вложенные 'if' не поддерживаются: допускается только один уровень",
                        token.line,
                        self.source,
                    )
                conditional, index = self._parse_conditional(tokens, index)
                blocks.append(conditional)
                continue
            if token.kind is TokenKind.ELSE:
                raise StorySyntaxError(
                    "'else' без предшествующего 'if'", token.line, self.source
                )
            raise StorySyntaxError(
                f"неожиданный элемент '{token.value}'", token.line, self.source
            )
        return blocks

    def _parse_conditional(
        self, tokens: list[Token], index: int
    ) -> tuple[Conditional, int]:
        token = tokens[index]
        raw = token.value.strip()
        if raw.endswith(":"):
            raw = raw[:-1].strip()
        if not VARIABLE_RE.match(raw):
            raise StorySyntaxError(
                f"некорректное условие '{token.value}': ожидалось 'if имя:'",
                token.line,
                self.source,
            )
        then_tokens, next_index = _collect_indented(
            tokens, index + 1, len(tokens), token.indent
        )
        if not then_tokens:
            raise StorySyntaxError(
                f"у 'if {raw}:' нет тела: добавьте строки с отступом",
                token.line,
                self.source,
            )
        else_tokens: list[Token] = []
        if next_index < len(tokens) and tokens[next_index].kind is TokenKind.ELSE:
            else_token = tokens[next_index]
            if else_token.indent != token.indent:
                raise StorySyntaxError(
                    "'else' должен быть на том же уровне, что и 'if'",
                    else_token.line,
                    self.source,
                )
            else_tokens, next_index = _collect_indented(
                tokens, next_index + 1, len(tokens), token.indent
            )
            if not else_tokens:
                raise StorySyntaxError(
                    "'else' без тела: добавьте строки с отступом",
                    else_token.line,
                    self.source,
                )
        then_blocks = self._parse_blocks(
            then_tokens, base_indent=token.indent, in_conditional=True
        )
        else_blocks = self._parse_blocks(
            else_tokens, base_indent=token.indent, in_conditional=True
        )
        return (
            Conditional(
                condition=raw,
                then_blocks=then_blocks,
                else_blocks=else_blocks,
                line=token.line,
            ),
            next_index,
        )

    def _parse_choice(self, token: Token) -> Choice:
        if "->" not in token.value:
            raise StorySyntaxError(
                f"ожидалось '-> node_id' после выбора '> {token.value}'",
                token.line,
                self.source,
            )
        text, target = token.value.rsplit("->", 1)
        text = text.strip()
        target = target.strip()
        if not text:
            raise StorySyntaxError("у выбора нет текста", token.line, self.source)
        if not NODE_ID_RE.match(target):
            raise StorySyntaxError(
                f"некорректный идентификатор узла '{target}' в выборе '{text}'",
                token.line,
                self.source,
            )
        return Choice(text=text, target=target, line=token.line)

    def _parse_action(self, token: Token) -> Action:
        if token.kind is TokenKind.SET:
            match = SET_RE.match(token.value)
            if not match:
                raise StorySyntaxError(
                    f"ожидалось 'set имя = значение', получено 'set {token.value}'",
                    token.line,
                    self.source,
                )
            name, raw_value = match.group(1), match.group(2).strip()
            return Action(
                kind="set",
                name=name,
                value=_parse_literal(raw_value, token.line, self.source),
                line=token.line,
            )
        raw = token.value.strip()
        if raw.startswith("item "):
            raw = raw[len("item "):].strip()
        if not raw:
            raise StorySyntaxError("пустое имя предмета", token.line, self.source)
        kind = "add" if token.kind is TokenKind.ADD else "remove"
        return Action(kind=kind, name=raw, line=token.line)

    def _parse_end(self, token: Token) -> EndBlock:
        ending = token.value.strip()
        if not NODE_ID_RE.match(ending):
            raise StorySyntaxError(
                f"некорректный идентификатор концовки '{ending}'",
                token.line,
                self.source,
            )
        return EndBlock(ending=ending, line=token.line)


def _collect_indented(
    tokens: list[Token], index: int, end: int, parent_indent: int
) -> tuple[list[Token], int]:
    """Collect tokens indented deeper than ``parent_indent``.

    Blank lines are treated as part of the block and trimmed at the edges so
    paragraph separators inside ``if``/``else`` survive.
    """

    collected: list[Token] = []
    while index < end:
        token = tokens[index]
        if token.kind is TokenKind.BLANK:
            collected.append(token)
            index += 1
            continue
        if token.indent <= parent_indent:
            break
        collected.append(token)
        index += 1
    while collected and collected[0].kind is TokenKind.BLANK:
        collected.pop(0)
    while collected and collected[-1].kind is TokenKind.BLANK:
        collected.pop()
    return collected, index


def _parse_literal(raw: str, line: int, source: str) -> object:
    lowered = raw.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if INT_RE.match(raw):
        return int(raw)
    if FLOAT_RE.match(raw):
        return float(raw)
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
        try:
            value = ast.literal_eval(raw)
        except (ValueError, SyntaxError) as exc:
            raise StorySyntaxError(
                f"не удалось разобрать строку {raw!r}", line, source
            ) from exc
        if isinstance(value, str):
            return value
    raise StorySyntaxError(
        "недопустимое значение: ожидалось true/false, число или строка в кавычках",
        line,
        source,
    )


def parse(text: str, source: str = "<story>") -> Story:
    """Parse DSL text into a :class:`Story`."""

    return Parser(source).parse(text)


def parse_file(path: str | Path) -> Story:
    """Read and parse a ``.story`` file."""

    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    story = parse(text, source=str(file_path))
    story.path = str(file_path)
    return story
