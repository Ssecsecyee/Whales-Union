"""Conservative conversion between one stacked fraction and notebook source."""

import re


_ATOM = re.compile(r"[+-]?(?:[A-Za-z][A-Za-z0-9_]*|[0-9]+)")

def _unwrap(source: str) -> str:
    if source.startswith("(") and source.endswith(")"):
        depth = 0
        for index, char in enumerate(source):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    if index == len(source) - 1:
                        return source[1:-1].strip()
                    break
    return source


def fraction_fields(source: str) -> tuple[str, str] | None:
    """Recognize a whole-cell quotient without rewriting expressions or commands."""
    source = source.strip()
    if not source:
        return "", ""
    if any(char in source for char in "[]{}=;,\r\n"):
        return None
    depth = 0
    slash = None
    previous = ""
    for index, char in enumerate(source):
        if char.isspace():
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return None
        elif depth == 0:
            if char == "/":
                if slash is not None:
                    return None
                slash = index
            elif char == "*" and slash is not None:
                return None
            elif char in "+-" and previous not in ("", "^", "/", "*", "+", "-"):
                return None
        previous = char
    if depth != 0 or slash is None:
        return None
    numerator, denominator = source[:slash].strip(), source[slash + 1:].strip()
    if not numerator or not denominator:
        return None
    inner_denominator = _unwrap(denominator)
    if inner_denominator == denominator and not _ATOM.fullmatch(denominator):
        # In the algebra grammar 1/2x is (1/2)*x, not 1/(2x).
        return None
    return _unwrap(numerator), inner_denominator
