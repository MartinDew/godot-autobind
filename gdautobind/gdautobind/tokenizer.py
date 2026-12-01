"""Minimal C++ lexer: enough to find annotated declarations, not a full C++ front end."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


class ParseError(Exception):
    def __init__(self, path: str, line: int, message: str):
        super().__init__(f"{path}:{line}: {message}")
        self.path = path
        self.line = line


@dataclass
class Token:
    kind: str  # ident, number, string, char, punct
    text: str
    line: int

    def is_(self, text: str) -> bool:
        return self.kind != "string" and self.text == text


@dataclass
class Lexed:
    tokens: list[Token]
    # (line, text) of every preprocessor directive, continuation lines joined.
    directives: list[tuple[int, str]] = field(default_factory=list)


_PUNCT2 = {"::", "->", "&&", "||", "==", "!=", "<=", "+=", "-=", "*=", "/=", "|=", "&=", "^=", "++", "--", "<<"}
_IDENT = re.compile(r"[A-Za-z_]\w*")
_NUMBER = re.compile(r"(?:0[xX][0-9a-fA-F']+|0[bB][01']+|(?:\d[\d']*\.?[\d']*|\.\d[\d']*)(?:[eEpP][+-]?\d+)?)[uUlLfF]*")
_STRING_PREFIX = re.compile(r"(?:u8|u|U|L)?(?=[\"'])")


def tokenize(text: str, path: str) -> Lexed:
    tokens: list[Token] = []
    directives: list[tuple[int, str]] = []
    i = 1 if text.startswith("\ufeff") else 0
    line = 1
    n = len(text)
    at_line_start = True
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
            at_line_start = True
            continue
        if c in " \t\r\f\v":
            i += 1
            continue
        if c == "#" and at_line_start:
            start_line = line
            buf = []
            while i < n and text[i] != "\n":
                if text[i] == "\\" and i + 1 < n and text[i + 1] == "\n":
                    i += 2
                    line += 1
                    continue
                buf.append(text[i])
                i += 1
            directives.append((start_line, "".join(buf).strip()))
            continue
        at_line_start = False
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                raise ParseError(path, line, "unterminated block comment")
            line += text.count("\n", i, end)
            i = end + 2
            continue
        m = _STRING_PREFIX.match(text, i)
        if m and m.end() < n and text[m.end()] in "\"'":
            quote = text[m.end()]
            j = m.end() + 1
            while j < n and text[j] != quote:
                if text[j] == "\\":
                    j += 1
                if j < n and text[j] == "\n":
                    raise ParseError(path, line, "unterminated literal")
                j += 1
            if j >= n:
                raise ParseError(path, line, "unterminated literal")
            tokens.append(Token("string" if quote == '"' else "char", text[i : j + 1], line))
            i = j + 1
            continue
        m = _IDENT.match(text, i)
        if m:
            tokens.append(Token("ident", m.group(), line))
            i = m.end()
            continue
        m = _NUMBER.match(text, i)
        if m and m.end() > i:
            tokens.append(Token("number", m.group(), line))
            i = m.end()
            continue
        two = text[i : i + 2]
        if two in _PUNCT2:
            tokens.append(Token("punct", two, line))
            i += 2
            continue
        # '>' stays single so nested template closers ">>" split naturally.
        tokens.append(Token("punct", c, line))
        i += 1
    return Lexed(tokens, directives)


_WORDLIKE = {"ident", "number", "string", "char"}


def join(tokens: list[Token]) -> str:
    """Render tokens back to compact C++ text."""
    out: list[str] = []
    prev: Token | None = None
    for tok in tokens:
        if prev is not None:
            if prev.kind in _WORDLIKE and tok.kind in _WORDLIKE:
                out.append(" ")
            elif prev.text == ",":
                out.append(" ")
            elif tok.text in ("*", "&", "&&") and prev.text not in ("(", "<", "::", "*", "&"):
                out.append(" ")
        out.append(tok.text)
        prev = tok
    return "".join(out)
