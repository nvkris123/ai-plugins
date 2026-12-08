"""What the SDLC scripts need from Python 3.11 (`tomllib`, `StrEnum`), for Python 3.8 and newer.

On 3.11 and newer this module re-exports the standard library's own `tomllib` and `StrEnum`. On older
Pythons it supplies a `StrEnum` and a small TOML reader (`loads`, `TOMLDecodeError`). The reader handles the
subset this plugin's files use: comments, `[table.names]`, `key = value`, basic and literal strings (also the
multi-line literal `'''` form), numbers, booleans and arrays. Anything else raises `TOMLDecodeError`.
tests/sdlc/test_py_compat.py checks it against `tomllib` on every TOML file in the repo.
"""
from __future__ import annotations

import re
from enum import Enum
from types import SimpleNamespace

class ShimStrEnum(str, Enum):
    """A str-valued Enum whose str() and format() are the value, like the 3.11 StrEnum."""

    def __str__(self) -> str:
        return str(self.value)

    def __format__(self, spec: str) -> str:
        return format(str(self.value), spec)


try:
    from enum import StrEnum
except ImportError:  # Python before 3.11
    StrEnum = ShimStrEnum


class TOMLDecodeError(ValueError):
    """The text isn't TOML, or uses TOML this reader doesn't support."""


_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
_NUMBER = re.compile(r"[+-]?\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?")
_SPACES = " \t"
_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}
_UNICODE_ESCAPE_LENGTH = {"u": 4, "U": 8}
_LITERAL_FENCE = "'''"
_BASIC_FENCE = '"""'


class _Reader:
    """A recursive-descent reader over the whole text, so multi-line strings and arrays need no special case."""

    def __init__(self, text: str) -> None:
        self.text = text.replace("\r\n", "\n")
        self.pos = 0

    def fail(self, message: str) -> TOMLDecodeError:
        line = self.text.count("\n", 0, self.pos) + 1
        return TOMLDecodeError(f"{message} (line {line})")

    def peek(self, count: int = 1) -> str:
        return self.text[self.pos:self.pos + count]

    def skip_spaces(self) -> None:
        while self.peek() and self.peek() in _SPACES:
            self.pos += 1

    def skip_comment(self) -> None:
        if self.peek() == "#":
            while self.peek() and self.peek() != "\n":
                self.pos += 1

    def skip_blank(self) -> None:
        """Skip spaces, comments and newlines."""
        while self.peek() and (self.peek() in _SPACES or self.peek() == "\n" or self.peek() == "#"):
            self.skip_spaces()
            self.skip_comment()
            if self.peek() == "\n":
                self.pos += 1

    def end_of_line(self) -> None:
        self.skip_spaces()
        self.skip_comment()
        if self.peek() not in ("", "\n"):
            raise self.fail(f"unexpected {self.peek()!r}")

    # keys and tables

    def key(self) -> str:
        quote = self.peek()
        if quote in ('"', "'"):
            return self.string()
        match = _BARE_KEY.match(self.text, self.pos)
        if not match:
            raise self.fail(f"expected a key, found {quote!r}")
        self.pos = match.end()
        return match.group()

    def dotted_key(self) -> list[str]:
        names = [self.key()]
        self.skip_spaces()
        while self.peek() == ".":
            self.pos += 1
            self.skip_spaces()
            names.append(self.key())
            self.skip_spaces()
        return names

    # values

    def value(self) -> object:
        self.skip_spaces()
        char = self.peek()
        if self.peek(3) == _BASIC_FENCE:
            raise self.fail('multi-line """ strings are not supported')
        if self.peek(3) == _LITERAL_FENCE:
            return self.multiline_literal()
        if char in ('"', "'"):
            return self.string()
        if char == "[":
            return self.array()
        for word, result in (("true", True), ("false", False)):
            if self.text.startswith(word, self.pos):
                self.pos += len(word)
                return result
        match = _NUMBER.match(self.text, self.pos)
        if not match:
            raise self.fail(f"unsupported value starting {self.peek(10)!r}")
        self.pos = match.end()
        raw = match.group().replace("_", "")
        return float(raw) if any(mark in raw for mark in ".eE") else int(raw)

    def multiline_literal(self) -> str:
        start = self.pos + len(_LITERAL_FENCE)
        end = self.text.find(_LITERAL_FENCE, start)
        if end < 0:
            raise self.fail("unterminated ''' string")
        body = self.text[start:end]
        self.pos = end + len(_LITERAL_FENCE)
        return body[1:] if body.startswith("\n") else body

    def string(self) -> str:
        quote = self.peek()
        self.pos += 1
        if quote == "'":
            end = self.text.find("'", self.pos)
            if end < 0 or "\n" in self.text[self.pos:end]:
                raise self.fail("unterminated literal string")
            body, self.pos = self.text[self.pos:end], end + 1
            return body
        return self.basic_string_body()

    def basic_string_body(self) -> str:
        chars: list[str] = []
        while True:
            char = self.peek()
            self.pos += 1
            if char in ("", "\n"):
                raise self.fail("unterminated string")
            if char == '"':
                return "".join(chars)
            chars.append(self.escape() if char == "\\" else char)

    def escape(self) -> str:
        char = self.peek()
        self.pos += 1
        if char in _ESCAPES:
            return _ESCAPES[char]
        digits = _UNICODE_ESCAPE_LENGTH.get(char)
        if digits is None:
            raise self.fail(f"bad escape \\{char}")
        code = self.peek(digits)
        self.pos += digits
        try:
            return chr(int(code, 16))
        except (ValueError, OverflowError):
            raise self.fail(f"bad \\{char}{code}") from None

    def array(self) -> list[object]:
        self.pos += 1
        items: list[object] = []
        while True:
            self.skip_blank()
            if self.peek() == "]":
                self.pos += 1
                return items
            items.append(self.value())
            self.skip_blank()
            if self.peek() == ",":
                self.pos += 1
            elif self.peek() != "]":
                raise self.fail("expected ',' or ']' in an array")


def _enter_table(root: dict, names: list[str], defined: set[tuple[str, ...]], reader: _Reader) -> dict:
    path = tuple(names)
    if path in defined:
        raise reader.fail(f"table [{'.'.join(names)}] defined twice")
    defined.add(path)
    table = root
    for name in names:
        table = table.setdefault(name, {})
        if not isinstance(table, dict):
            raise reader.fail(f"{name!r} is not a table")
    return table


def loads(text: str) -> dict:
    """Parse TOML text (the subset in the module docstring) into a dict."""
    reader = _Reader(text)
    root: dict = {}
    table = root
    defined: set[tuple[str, ...]] = set()
    while True:
        reader.skip_blank()
        if not reader.peek():
            return root
        if reader.peek() == "[":
            if reader.peek(2) == "[[":
                raise reader.fail("arrays of tables are not supported")
            reader.pos += 1
            reader.skip_spaces()
            names = reader.dotted_key()
            if reader.peek() != "]":
                raise reader.fail("expected ']'")
            reader.pos += 1
            table = _enter_table(root, names, defined, reader)
        else:
            name = reader.key()
            reader.skip_spaces()
            if reader.peek() != "=":
                raise reader.fail(f"expected '=' after {name!r}")
            reader.pos += 1
            if name in table:
                raise reader.fail(f"key {name!r} set twice")
            table[name] = reader.value()
        reader.end_of_line()


try:
    import tomllib
except ImportError:  # Python before 3.11
    tomllib = SimpleNamespace(loads=loads, TOMLDecodeError=TOMLDecodeError)
